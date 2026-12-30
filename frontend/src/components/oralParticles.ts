import * as THREE from 'three'

export type OralParticleRegion = {
  /** Position in the centered model's display coordinates, before root rotation. */
  center: readonly [number, number, number]
  radius: number
  /** Visual emphasis between 0 and 1, supplied by a reviewed localization result. */
  intensity: number
}

export function createOralParticles(
  model: THREE.Object3D,
  regions: readonly OralParticleRegion[]
) {
  const group = new THREE.Group()
  group.name = 'oral-digital-particles'
  const positions: number[] = []
  const colors: number[] = []
  const blue = new THREE.Color('#3c8dea')
  const teal = new THREE.Color('#28b6ac')
  let seed = 8317
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
  const point = (x: number, y: number, z: number, emphasis = 0) => {
    positions.push(x, y, z)
    const color = blue.clone().lerp(teal, random() * 0.75 + emphasis * 0.25)
    colors.push(color.r, color.g, color.b)
  }
  // Surround the solid anatomy with a light ellipsoidal digital field.
  for (let i = 0; i < 1350; i++) {
    const theta = random() * Math.PI * 2
    const vertical = random() * 2 - 1
    const radial = Math.sqrt(1 - vertical * vertical)
    const shell = 1.08 + random() * 0.2
    point(
      Math.cos(theta) * radial * 1.72 * shell,
      vertical * 1.55 * shell,
      Math.sin(theta) * radial * 1.18 * shell
    )
  }
  // Sample the actual mesh so the closer particles follow its silhouette.
  model.updateWorldMatrix(true, true)
  const parentInverse = model.parent
    ? model.parent.matrixWorld.clone().invert()
    : new THREE.Matrix4()
  model.traverse((object) => {
    if (!(object instanceof THREE.Mesh)) return
    const vertices = object.geometry.getAttribute('position')
    if (!vertices) return
    const position = new THREE.Vector3()
    for (let i = 0; i < 85; i++) {
      position.fromBufferAttribute(
        vertices,
        Math.floor(random() * vertices.count)
      )
      position
        .applyMatrix4(object.matrixWorld)
        .applyMatrix4(parentInverse)
        .multiplyScalar(1.09)
      point(
        position.x + (random() - 0.5) * 0.12,
        position.y + (random() - 0.5) * 0.12,
        position.z + (random() - 0.5) * 0.12
      )
    }
  })
  for (const region of regions.slice(0, 8)) {
    if (
      !region.center.every(Number.isFinite) ||
      !Number.isFinite(region.radius) ||
      !Number.isFinite(region.intensity)
    )
      continue
    const count = Math.round(
      1100 * THREE.MathUtils.clamp(region.intensity, 0, 1)
    )
    const radius = THREE.MathUtils.clamp(region.radius, 0.05, 0.8)
    for (let i = 0; i < count; i++) {
      const theta = random() * Math.PI * 2
      const vertical = random() * 2 - 1
      const radial = Math.sqrt(1 - vertical * vertical)
      const distance = radius * Math.cbrt(random())
      point(
        region.center[0] + Math.cos(theta) * radial * distance,
        region.center[1] + vertical * distance,
        region.center[2] + Math.sin(theta) * radial * distance,
        1
      )
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute(
    'position',
    new THREE.Float32BufferAttribute(positions, 3)
  )
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  const material = new THREE.ShaderMaterial({
    uniforms: { time: { value: 0 }, pixelRatio: { value: 1 } },
    vertexColors: true,
    transparent: true,
    depthWrite: false,
    depthTest: true,
    vertexShader: `
      uniform float time;
      uniform float pixelRatio;
      varying vec3 tint;
      varying float alpha;
      void main() {
        tint = color;
        vec3 p = position;
        float phase = position.x * 9.0 + position.y * 7.0 + position.z * 5.0;
        p += .016 * vec3(sin(time * .42 + phase), cos(time * .35 + phase), sin(time * .3 + phase));
        vec4 view = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * view;
        gl_PointSize = clamp(10.0 / -view.z, 1.3, 3.2) * pixelRatio;
        alpha = .36 + .18 * sin(phase + time * .5);
      }
    `,
    fragmentShader: `
      varying vec3 tint;
      varying float alpha;
      void main() {
        float distanceToCenter = length(gl_PointCoord - .5);
        float edge = 1.0 - smoothstep(.22, .5, distanceToCenter);
        if (edge < .01) discard;
        gl_FragColor = vec4(tint, alpha * edge);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `
  })
  group.add(new THREE.Points(geometry, material))
  return {
    group,
    update(time: number, pixelRatio: number) {
      material.uniforms.time.value = time
      material.uniforms.pixelRatio.value = pixelRatio
    },
    dispose() {
      geometry.dispose()
      material.dispose()
    }
  }
}
