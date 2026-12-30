"""Read an approved, de-identified single-frame CT series into a local HU grid."""
import io
import struct
import warnings
import zipfile
import zlib

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, ImplicitVRLittleEndian

MAX_SLICES = 256
MAX_VOXELS = 12 * 1024 * 1024
MAX_EXPANDED = 32 * 1024 * 1024
DIRECTION_TOLERANCE = 1e-4
POSITION_TOLERANCE_MM = 0.01

class CTInputError(ValueError):
    pass

def _check(condition, message):
    if not condition:
        raise CTInputError(message)

def _vector(ds, field, length):
    value = np.asarray(getattr(ds, field), dtype=float)
    _check(value.shape == (length,) and np.isfinite(value).all(), "Invalid CT geometry vector")
    return value

def _load_slices(payload):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files = [item for item in archive.infolist() if not item.is_dir()]
        _check(2 <= len(files) <= MAX_SLICES, "Expected 2 to 256 DICOM slices")
        _check(len({item.filename for item in files}) == len(files), "Duplicate archive member")
        _check(sum(item.file_size for item in files) <= MAX_EXPANDED, "Expanded CT archive exceeds size limit")
        for item in files:
            _check(not (item.flag_bits & 1), "Encrypted CT archives are unsupported")
            with archive.open(item) as stream:
                raw = stream.read(item.file_size + 1)
            _check(len(raw) == item.file_size, "Truncated DICOM archive member")
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                yield pydicom.dcmread(io.BytesIO(raw))

def _slice_identity(ds):
    _check(ds.Modality == "CT" and ds.SOPClassUID == CTImageStorage
           and int(getattr(ds, "NumberOfFrames", 1)) == 1, "Only single-frame CT Image Storage is supported")
    _check(ds.file_meta.TransferSyntaxUID in {ExplicitVRLittleEndian, ImplicitVRLittleEndian},
           "Only uncompressed little-endian CT is supported")
    _check(getattr(ds, "PatientIdentityRemoved", "") == "YES"
           and getattr(ds, "BurnedInAnnotation", "") == "NO"
           and not any(getattr(ds, key, "") for key in ("PatientName", "PatientID", "PatientBirthDate",
                       "PatientAddress", "OtherPatientIDs", "OtherPatientIDsSequence")),
           "CT must be de-identified with no burned-in annotation")
    identifiers = tuple(str(getattr(ds, name)) for name in
                        ("StudyInstanceUID", "SeriesInstanceUID", "FrameOfReferenceUID", "SOPInstanceUID"))
    _check(all(identifiers), "Required DICOM identifiers are missing")
    return identifiers

def _decode_pixels(ds, shape):
    _check(ds.SamplesPerPixel == 1 and ds.PhotometricInterpretation == "MONOCHROME2"
           and ds.BitsAllocated == 16 and 1 <= ds.BitsStored <= 16
           and ds.HighBit == ds.BitsStored - 1 and ds.PixelRepresentation in (0, 1)
           and len(ds.PixelData) == 2 * shape[0] * shape[1], "Unsupported CT pixel encoding")
    slope, intercept = float(ds.RescaleSlope), float(ds.RescaleIntercept)
    _check(np.isfinite([slope, intercept]).all() and 0 < abs(slope) <= 1e6 and abs(intercept) <= 1e8
           and getattr(ds, "RescaleType", "HU") == "HU", "Invalid Hounsfield calibration")
    return ds.pixel_array.astype(np.float32) * slope + intercept

def reconstruct(payload):
    """Return an NPY volume [z,y,x] and its DICOM LPS affine components."""
    try:
        slices = list(_load_slices(payload))
        first = slices[0]
        orientation = _vector(first, "ImageOrientationPatient", 6)
        dx, dy = orientation[:3], orientation[3:]
        _check(np.allclose([np.linalg.norm(dx), np.linalg.norm(dy), dx @ dy], [1, 1, 0],
                           atol=DIRECTION_TOLERANCE, rtol=0), "CT orientation must be orthonormal")
        dx = dx / np.linalg.norm(dx)
        dy = dy - (dx @ dy) * dx
        dy /= np.linalg.norm(dy)
        dz = np.cross(dx, dy)
        spacing_yx = _vector(first, "PixelSpacing", 2)
        _check(np.all((spacing_yx >= 1e-4) & (spacing_yx <= 1000)), "Pixel spacing is outside supported range")
        shape = (int(first.Rows), int(first.Columns))
        _check(all(0 < size <= 1024 for size in shape) and len(slices) * shape[0] * shape[1] <= MAX_VOXELS,
               "CT grid exceeds voxel limit")
        series = _slice_identity(first)[:3]
        seen = set()
        ordered = []
        for ds in slices:
            identity = _slice_identity(ds)
            _check(identity[:3] == series and identity[3] not in seen, "Mixed series or duplicate slice UID")
            seen.add(identity[3])
            _check((ds.Rows, ds.Columns) == shape
                   and np.allclose(_vector(ds, "ImageOrientationPatient", 6), orientation,
                                   atol=DIRECTION_TOLERANCE, rtol=0)
                   and np.allclose(_vector(ds, "PixelSpacing", 2), spacing_yx, atol=1e-5, rtol=0),
                   "Inconsistent CT shape, orientation or pixel spacing")
            origin = _vector(ds, "ImagePositionPatient", 3)
            _check(np.all(np.abs(origin) <= 1e6), "CT origin is outside supported range")
            ordered.append((float(origin @ dz), origin, ds))
        ordered.sort(key=lambda row: row[0])
        origin = ordered[0][1]
        offsets = np.array([item[0] - ordered[0][0] for item in ordered])
        z_spacing = float((offsets[-1]) / (len(offsets) - 1))
        _check(z_spacing <= 1000 and np.all(np.diff(offsets) > POSITION_TOLERANCE_MM) and
               np.allclose(offsets, np.arange(len(offsets)) * z_spacing, atol=POSITION_TOLERANCE_MM, rtol=0),
               "Duplicate or irregularly spaced CT slice positions")
        volume = np.empty((len(ordered), *shape), dtype="<f4")
        for index, (_, position, ds) in enumerate(ordered):
            _check(np.allclose(position, origin + offsets[index] * dz, atol=POSITION_TOLERANCE_MM, rtol=0),
                   "Tilted or shifted CT stacks are unsupported")
            volume[index] = _decode_pixels(ds, shape)
        geometry = dict(shape_zyx=list(volume.shape), spacing_xyz_mm=[*spacing_yx[::-1].tolist(), z_spacing],
                        origin_lps_mm=origin.tolist(), direction_x=dx.tolist(),
                        direction_y=dy.tolist(), direction_z=dz.tolist())
        buffer = io.BytesIO()
        np.save(buffer, volume, allow_pickle=False)
        return buffer.getvalue(), geometry
    except CTInputError:
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, InvalidDicomError, AttributeError, KeyError, OSError, OverflowError, RuntimeError,
            NotImplementedError, TypeError, ValueError, Warning) as exc:
        raise CTInputError("Invalid DICOM archive or unsupported CT pixel data") from exc

def map_marker(geometry, space, position):
    origin = np.array(geometry["origin_lps_mm"])
    steps = np.array([geometry[f"direction_{axis}"] for axis in "xyz"]).T * geometry["spacing_xyz_mm"]
    point = np.array(position)
    voxel = point if space == "voxel_xyz" else np.linalg.solve(steps, point - origin)
    limits = np.array(geometry["shape_zyx"][::-1]) - 1
    if not np.isfinite(voxel).all() or np.any(voxel < -1e-6) or np.any(voxel > limits + 1e-6):
        raise CTInputError("Marker is outside the reconstructed CT volume")
    voxel = np.clip(voxel, 0, limits)
    return voxel.tolist(), (origin + steps @ voxel).tolist()

def render_slice(volume_bytes, plane, index, center, width):
    volume = np.load(io.BytesIO(volume_bytes), allow_pickle=False)
    axis = {"axial": 0, "coronal": 1, "sagittal": 2}[plane]
    if index >= volume.shape[axis]:
        raise CTInputError("Slice is outside the reconstructed CT volume")
    slice_pixels = np.take(volume, index, axis=axis)
    pixels = np.clip((slice_pixels - center + width / 2) * (255 / width), 0, 255).astype(np.uint8)

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data))

    header = struct.pack("!2I5B", pixels.shape[1], pixels.shape[0], 8, 0, 0, 0, 0)
    scanlines = b"".join(b"\x00" + row.tobytes() for row in pixels)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b"")
