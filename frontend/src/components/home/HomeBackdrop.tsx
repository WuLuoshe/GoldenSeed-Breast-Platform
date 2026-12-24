import { useEffect, useRef } from 'react'
import '../../styles/home-backdrop.css'

type Particle = { x: number; y: number; r: number; vx: number; vy: number; a: number; tone: number }
type Blob = { x: number; y: number; r: number; vx: number; vy: number; alpha: number; tone: number }

const palette = ['rgb(56 120 196)', 'rgb(40 148 148)', 'rgb(126 116 196)']
const toneRgb = ['56,120,196', '40,148,148', '126,116,196']

// 公共首页底层背景：Canvas 2D 粒子 + 正弦波 + 缓慢光晕，随页面滚动进度平滑联动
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
    let progress = 0
    let target = 0
    let particles: Particle[] = []
    let blobs: Blob[] = []

    function measure() {
      // 以首屏高度为基准，滚动一屏内完成 0 → 1 的过渡，保证首屏内即可感知
      target = Math.min(1, Math.max(0, window.scrollY / Math.max(1, window.innerHeight)))
    }

    function build() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      width = window.innerWidth
      height = window.innerHeight
      canvasEl.width = Math.round(width * ratio)
      canvasEl.height = Math.round(height * ratio)
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      const mobile = width <= 700
      const count = mobile
        ? Math.max(250, Math.min(500, Math.round((width * height) / 900)))
        : Math.max(600, Math.min(1200, Math.round((width * height) / 2400)))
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
        const radius = blob.r * (1 + progress * 0.12)
        const gradient = context.createRadialGradient(blob.x - progress * 60, blob.y - progress * 40, 0, blob.x - progress * 60, blob.y - progress * 40, radius)
        const alpha = blob.alpha * (1 + progress * 0.3)
        gradient.addColorStop(0, 'rgba(' + toneRgb[blob.tone] + ',' + alpha + ')')
        gradient.addColorStop(0.6, 'rgba(' + toneRgb[blob.tone] + ',' + (alpha * 0.4) + ')')
        gradient.addColorStop(1, 'rgba(' + toneRgb[blob.tone] + ',0)')
        context.fillStyle = gradient
        context.beginPath()
        context.arc(blob.x - progress * 60, blob.y - progress * 40, radius, 0, Math.PI * 2)
        context.fill()
      }

      for (let line = 0; line < 2; line += 1) {
        const amplitude = 26 + progress * 26 + line * 18
        const baseline = height * (0.58 + line * 0.16) - progress * 46
        const stroke = context.createLinearGradient(0, 0, width, 0)
        const strong = (line === 0 ? 0.46 : 0.36) + progress * 0.12
        const weak = (line === 0 ? 0.4 : 0.32) + progress * 0.1
        stroke.addColorStop(0, 'rgba(56,120,196,0)')
        stroke.addColorStop(0.22, line === 0 ? 'rgba(56,120,196,' + strong + ')' : 'rgba(40,148,148,' + strong + ')')
        stroke.addColorStop(0.72, line === 0 ? 'rgba(64,132,200,' + weak + ')' : 'rgba(46,150,146,' + weak + ')')
        stroke.addColorStop(1, 'rgba(126,116,196,0)')
        context.beginPath()
        for (let x = 0; x <= width; x += 8) {
          const y = baseline + Math.sin((x / Math.max(width, 1)) * Math.PI * 2 * (1.2 + line * 0.5) + phase + line) * amplitude
          if (x === 0) context.moveTo(x, y)
          else context.lineTo(x, y)
        }
        context.strokeStyle = stroke
        context.lineWidth = 2 + progress * 0.8
        context.stroke()
      }

      const lift = progress * 38
      const boost = 0.85 + progress * 0.45
      for (let tone = 0; tone < palette.length; tone += 1) {
        context.fillStyle = palette[tone]
        for (const particle of particles) {
          if (particle.tone !== tone) continue
          if (particle.r > 6) {
            context.globalAlpha = Math.min(0.9, particle.a * boost * 0.55)
            context.beginPath()
            context.arc(particle.x, particle.y - lift, particle.r * 2.4, 0, Math.PI * 2)
            context.fill()
          }
          context.globalAlpha = Math.min(0.92, particle.a * boost)
          context.beginPath()
          context.arc(particle.x, particle.y - lift, particle.r, 0, Math.PI * 2)
          context.fill()
        }
      }
      context.globalAlpha = 1
    }

    function step() {
      progress += (target - progress) * 0.09
      if (Math.abs(target - progress) < 0.001) progress = target
      phase += 0.008 + progress * 0.012
      const speed = 1 + progress * 1.5
      const bias = (progress - 0.5) * 0.06
      for (const particle of particles) {
        particle.x += particle.vx * speed
        particle.y += particle.vy * speed + bias
        if (particle.x < -12) particle.x = width + 12
        if (particle.x > width + 12) particle.x = -12
        if (particle.y < -12) particle.y = height + 12
        if (particle.y > height + 12) particle.y = -12
      }
      for (const blob of blobs) {
        blob.x += blob.vx * (1 + progress * 0.6)
        blob.y += blob.vy * (1 + progress * 0.6)
        if (blob.x < -blob.r) blob.x = width + blob.r
        if (blob.x > width + blob.r) blob.x = -blob.r
        if (blob.y < -blob.r) blob.y = height + blob.r
        if (blob.y > height + blob.r) blob.y = -blob.r
      }
    }

    function loop() {
      frame = requestAnimationFrame(loop)
      if (paused) return
      step()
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
      build()
      measure()
      if (motion.matches || paused) draw()
    }

    function onScroll() {
      target = Math.min(1, Math.max(0, window.scrollY / Math.max(1, window.innerHeight)))
      if (motion.matches || paused) {
        progress = target
        draw()
      }
    }

    function onVisibility() {
      paused = document.hidden
      if (paused || motion.matches) stop()
      else start()
    }

    function onMotion() {
      if (motion.matches) {
        stop()
        progress = target
        draw()
      } else if (!paused) {
        start()
      }
    }

    build()
    measure()
    draw()
    if (!motion.matches) start()
    const bodyObserver = new ResizeObserver(() => measure())
    bodyObserver.observe(document.body)
    window.addEventListener('resize', onResize)
    window.addEventListener('scroll', onScroll, { passive: true })
    document.addEventListener('visibilitychange', onVisibility)
    motion.addEventListener('change', onMotion)

    return () => {
      stop()
      bodyObserver.disconnect()
      window.removeEventListener('resize', onResize)
      window.removeEventListener('scroll', onScroll)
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
