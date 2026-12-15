"""Generate a small synthetic, de-identified CT archive for V1.0 integration."""
import argparse
import hashlib
import io
from pathlib import Path
import zipfile

import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian

UID_ROOT = "1.2.826.0.1.3680043.8.498.74817"

def synthetic_archive(positions=(0, 2, 4), *, identifying=False, shifted=False):
    # An oblique-to-display example with anisotropic spacing and known LPS coordinates.
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for index in reversed(range(len(positions))):
            instance = f"{UID_ROOT}.4.{index + 1}"
            meta = FileMetaDataset()
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
            meta.MediaStorageSOPClassUID = CTImageStorage
            meta.MediaStorageSOPInstanceUID = instance
            dataset = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
            dataset.SOPClassUID, dataset.SOPInstanceUID = CTImageStorage, instance
            dataset.StudyInstanceUID = f"{UID_ROOT}.1"
            dataset.SeriesInstanceUID = f"{UID_ROOT}.2"
            dataset.FrameOfReferenceUID = f"{UID_ROOT}.3"
            dataset.Modality = "CT"
            dataset.PatientName = "Synthetic^Identifier" if identifying else ""
            dataset.PatientID = ""
            dataset.PatientIdentityRemoved = "YES"
            dataset.BurnedInAnnotation = "NO"
            dataset.ImageOrientationPatient = [0, 1, 0, -1, 0, 0]
            dataset.ImagePositionPatient = [10 + int(shifted and index == 1), 20, 30 + positions[index]]
            dataset.PixelSpacing = [0.8, 0.5]
            dataset.Rows, dataset.Columns = 24, 32
            dataset.SamplesPerPixel = 1
            dataset.PhotometricInterpretation = "MONOCHROME2"
            dataset.BitsAllocated = dataset.BitsStored = 16
            dataset.HighBit = 15
            dataset.PixelRepresentation = 0
            dataset.RescaleSlope, dataset.RescaleIntercept, dataset.RescaleType = 2, -1024, "HU"
            y, x = np.mgrid[:24, :32]
            disk = (x - 15) ** 2 + (y - 12) ** 2 < (5 + index * 2) ** 2
            samples = np.where(disk, 900 + index * 50, 500 + x + index * 10).astype("<u2")
            dataset.PixelData = samples.tobytes()
            output = io.BytesIO()
            dataset.save_as(output, enforce_file_format=True)
            entry = zipfile.ZipInfo(f"slice-{index + 1}.dcm")
            archive.writestr(entry, output.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
    return archive_bytes.getvalue()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runtime/ct-synthetic.zip"))
    args = parser.parse_args()
    payload = synthetic_archive()
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.output.write_bytes(payload)
    print(hashlib.sha256(payload).hexdigest())

if __name__ == "__main__":
    main()
