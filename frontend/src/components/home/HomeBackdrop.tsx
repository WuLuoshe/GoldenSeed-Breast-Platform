import { useEffect, useRef } from 'react'
import '../../styles/home-backdrop.css'

type Particle = { x: number; y: number; r: number; vx: number; vy: number; a: number; tone: number }
type Blob = { x: number; y: number; r: number; vx: number; vy: number; alpha: number; tone: number }

const palette = ['rgb(56 120 196)', 'rgb(40 148 148)', 'rgb(126 116 196)']
const toneRgb = ['56,120,196', '40,148,148', '126,116,196']

// 公共首页底层背景：Canvas 2D 粒子 + 正弦波 + 缓慢光晕，不引入 Three.js
export default function HomeBackdrop() {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const element = canvas.current
    const surface = element?.getContext('2d')
    if (!element || !surface) return
    const canvasEl: HTMLCanvasElement = element
    const context: CanvasRenderingContext2D = surface
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let width = 0
    let height = 0
    let frame = 0
    let phase = 0
    let paused = false
    let particles: Particle[] = []
    let blobs: Blob[] = []

    function build() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      const previousWidth = width
      const previousHeight = height
      width = canvasEl.clientWidth
      height = canvasEl.clientHeight
      canvasEl.width = Math.round(width * ratio)
      canvasEl.height = Math.round(height * ratio)
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      // Mobile browser chrome resizes the viewport during a swipe. Keep the same field.
      if (previousWidth === width && previousHeight > 0) {
        for (const point of [...particles, ...blobs]) point.y *= height / previousHeight
        return
      }
      const mobile = width <= 700
      const baseCount = mobile
        ? Math.max(250, Math.min(500, Math.round((width * height) / 900)))
        : Math.max(600, Math.min(1200, Math.round((width * height) / 2400)))
      const count = Math.round(baseCount * 0.7)
      particles = Array.from({ length: count }, () => {
        const glow = Math.random() < 0.08
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          r: glow ? 6 + Math.random() * 9 : 1.2 + Math.random() * 2.4,
          vx: (Math.random() - 0.5) * 0.22,
          vy: (Math.random() - 0.5) * 0.22,
          a: glow ? 0.05 + Math.random() * 0.06 : 0.24 + Math.random() * 0.36,
          tone: Math.floor(Math.random() * palette.length)
        }
      })
      blobs = Array.from({ length: 3 }, (_, index) => ({
        x: width * (0.22 + index * 0.28),
        y: height * (0.3 + index * 0.2),
        r: Math.max(width, 960) * (0.26 + index * 0.05),
        vx: (index % 2 ? 1 : -1) * (0.18 + index * 0.05),
        vy: (index % 2 ? -1 : 1) * (0.12 + index * 0.04),
        alpha: 0.12 + index * 0.03,
        tone: index % palette.length
      }))
    }

    function draw() {
      context.clearRect(0, 0, width, height)

      for (const blob of blobs) {
        const gradient = context.createRadialGradient(blob.x, blob.y, 0, blob.x, blob.y, blob.r)
        gradient.addColorStop(0, 'rgba(' + toneRgb[blob.tone] + ',' + blob.alpha + ')')
        gradient.addColorStop(0.6, 'rgba(' + toneRgb[blob.tone] + ',' + (blob.alpha * 0.4) + ')')
        gradient.addColorStop(1, 'rgba(' + toneRgb[blob.tone] + ',0)')
        context.fillStyle = gradient
        context.beginPath()
        context.arc(blob.x, blob.y, blob.r, 0, Math.PI * 2)
        context.fill()
      }

      for (let line = 0; line < 2; line += 1) {
        const amplitude = 30 + line * 18
        const baseline = height * (0.58 + line * 0.16)
        const stroke = context.createLinearGradient(0, 0, width, 0)
        stroke.addColorStop(0, 'rgba(56,120,196,0)')
        stroke.addColorStop(0.22, line === 0 ? 'rgba(56,120,196,0.46)' : 'rgba(40,148,148,0.36)')
        stroke.addColorStop(0.72, line === 0 ? 'rgba(64,132,200,0.4)' : 'rgba(46,150,146,0.32)')
        stroke.addColorStop(1, 'rgba(126,116,196,0)')
        context.beginPath()
        for (let x = 0; x <= width; x += 8) {
          const y = baseline + Math.sin((x / Math.max(width, 1)) * Math.PI * 2 * (1.2 + line * 0.5) + phase + line) * amplitude
          if (x === 0) context.moveTo(x, y)
          else context.lineTo(x, y)
        }
        context.strokeStyle = stroke
        context.lineWidth = 2
        context.stroke()
      }

      for (let tone = 0; tone < palette.length; tone += 1) {
        context.fillStyle = palette[tone]
        for (const particle of particles) {
          if (particle.tone !== tone) continue
          if (particle.r > 6) {
            context.globalAlpha = particle.a * 0.55
            context.beginPath()
            context.arc(particle.x, particle.y, particle.r * 2.4, 0, Math.PI * 2)
            context.fill()
          }
          context.globalAlpha = particle.a
          context.beginPath()
          context.arc(particle.x, particle.y, particle.r, 0, Math.PI * 2)
          context.fill()
        }
      }
      context.globalAlpha = 1
    }

    function loop() {
      frame = requestAnimationFrame(loop)
      if (paused) return
      phase += 0.01
      for (const particle of particles) {
        particle.x += particle.vx
        particle.y += particle.vy
        if (particle.x < -12) particle.x = width + 12
        if (particle.x > width + 12) particle.x = -12
        if (particle.y < -12) particle.y = height + 12
        if (particle.y > height + 12) particle.y = -12
      }
      for (const blob of blobs) {
        blob.x += blob.vx
        blob.y += blob.vy
        if (blob.x < -blob.r) blob.x = width + blob.r
        if (blob.x > width + blob.r) blob.x = -blob.r
        if (blob.y < -blob.r) blob.y = height + blob.r
        if (blob.y > height + blob.r) blob.y = -blob.r
      }
      draw()
    }

    function start() {
      if (frame) return
      frame = requestAnimationFrame(loop)
    }

    function stop() {
      if (!frame) return
      cancelAnimationFrame(frame)
      frame = 0
    }

    function onResize() {
      if (width === canvasEl.clientWidth && height === canvasEl.clientHeight) return
      build()
      draw()
    }

    function onVisibility() {
      paused = document.hidden
      if (paused || motion.matches) stop()
      else start()
    }

    function onMotion() {
      if (motion.matches) {
        stop()
        draw()
      } else if (!paused) {
        start()
      }
    }

    build()
    draw()
    if (!motion.matches) start()
    const sizeObserver = new ResizeObserver(onResize)
    sizeObserver.observe(canvasEl)
    document.addEventListener('visibilitychange', onVisibility)
    motion.addEventListener('change', onMotion)

    return () => {
      stop()
      sizeObserver.disconnect()
      document.removeEventListener('visibilitychange', onVisibility)
      motion.removeEventListener('change', onMotion)
      particles = []
      blobs = []
      context.setTransform(1, 0, 0, 1, 0, 0)
      context.clearRect(0, 0, canvasEl.width, canvasEl.height)
    }
  }, [])

  return <canvas className="home-backdrop" ref={canvas} aria-hidden="true"/>
}
