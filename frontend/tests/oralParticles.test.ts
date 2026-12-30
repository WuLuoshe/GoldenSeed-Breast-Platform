import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { createOralParticles } from '../src/components/oralParticles'

describe('oral particle regions', () => {
  it('adds bounded local density only for valid supplied regions', () => {
    const model = new THREE.Group()
    const normal = createOralParticles(model, [])
    const emphasized = createOralParticles(model, [
      { center: [0, 0, 1], radius: 0.2, intensity: 0.5 }
    ])
    const points = emphasized.group.children[0] as THREE.Points
    const positions = points.geometry.getAttribute('position')
    expect(positions.count).toBe(1350 + 550)
    for (let i = 1350; i < positions.count; i++) {
      expect(
        new THREE.Vector3()
          .fromBufferAttribute(positions, i)
          .distanceTo(new THREE.Vector3(0, 0, 1))
      ).toBeLessThanOrEqual(0.200001)
    }
    const invalid = createOralParticles(model, [
      { center: [NaN, 0, 0], radius: 0.2, intensity: 1 }
    ])
    expect(
      (invalid.group.children[0] as THREE.Points).geometry.getAttribute(
        'position'
      ).count
    ).toBe(1350)
    normal.dispose()
    emphasized.dispose()
    invalid.dispose()
  })

  it('keeps sampled particles in the same model space when the parent rotates', () => {
    const root = new THREE.Group()
    const model = new THREE.Mesh(
      new THREE.SphereGeometry(0.6, 8, 8),
      new THREE.MeshBasicMaterial()
    )
    root.add(model)
    const before = createOralParticles(model, [])
    root.rotation.set(0.2, 0.7, -0.1)
    root.position.set(1, 2, 3)
    const after = createOralParticles(model, [])
    const original = (
      before.group.children[0] as THREE.Points
    ).geometry.getAttribute('position')
    const rotated = (
      after.group.children[0] as THREE.Points
    ).geometry.getAttribute('position')
    for (let i = 1350; i < original.count; i++) {
      expect(
        new THREE.Vector3()
          .fromBufferAttribute(original, i)
          .distanceTo(new THREE.Vector3().fromBufferAttribute(rotated, i))
      ).toBeLessThan(0.00001)
    }
    before.dispose()
    after.dispose()
    model.geometry.dispose()
    model.material.dispose()
  })
})
