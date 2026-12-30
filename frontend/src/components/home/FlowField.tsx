import { useEffect, useRef } from 'react'
import '../../styles/home-flow.css'

type Flow = {
  x: number
  y: number
  px: number
  py: number
  life: number
  max: number
  speed: number
  tone: number
}

const tones = ['228,241,255', '172,207,255', '200,227,255']

function hash(x: number, y: number) {
  const value = Math.sin(x * 127.1 + y * 311.7) * 43758.5453
  return value - Math.floor(value)
}

// 二维值噪声：为流场提供连续、有机的方向变化
function noise(x: number, y: number) {
  const xi = Math.floor(x)
  const yi = Math.floor(y)
  const xf = x - xi
  const yf = y - yi
  const u = xf * xf * (3 - 2 * xf)
  const v = yf * yf * (3 - 2 * yf)
  const a = hash(xi, yi)
  const b = hash(xi + 1, yi)
  const c = hash(xi, yi + 1)
  const d = hash(xi + 1, yi + 1)
  return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
}

// 首屏以下的背景层：基于噪声场的流场粒子，只在长卷区域运行
export default function FlowField() {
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
    let tick = 0
    let paused = false
    let visible = true
    let flows: Flow[] = []

    function spawn(initial: boolean): Flow {
      const x = Math.random() * Math.max(width, 1)
      const y = Math.random() * Math.max(height, 1)
      const max = 160 + Math.random() * 240
      return {
        x,
        y,
        px: x,
        py: y,
        life: initial ? Math.random() * max : 0,
        max,
        speed: 0.45 + Math.random() * 0.95,
        tone: Math.floor(Math.random() * tones.length)
      }
    }

    function build() {
      const host = canvasEl.parentElement
      if (!host) return
      width = host.clientWidth
      height = host.clientHeight
      // 区域很高时降低采样倍率，控制显存与绘制开销
      const ratio = height > 2600 ? 1 : Math.min(window.devicePixelRatio || 1, 1.6)
      canvasEl.width = Math.round(width * ratio)
      canvasEl.height = Math.round(height * ratio)
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      const count =
        width <= 700
          ? 90
          : Math.max(160, Math.min(420, Math.round((width * height) / 12000)))
      flows = Array.from({ length: count }, () => spawn(true))
    }

    function draw() {
      context.clearRect(0, 0, width, height)
      context.lineCap = 'round'
      for (const flow of flows) {
        const alpha = Math.sin((flow.life / flow.max) * Math.PI) * 0.55
        if (alpha <= 0.01) continue
        const color = 'rgba(' + tones[flow.tone] + ',' + alpha + ')'
        // 拖尾短线 + 粒子头部圆点，静止降级时也能看到粒子
        context.strokeStyle = color
        context.lineWidth = flow.speed > 1.05 ? 1.7 : 1.1
        context.beginPath()
        context.moveTo(flow.px, flow.py)
        context.lineTo(flow.x, flow.y)
        context.stroke()
        context.fillStyle = color
        context.beginPath()
        context.arc(flow.x, flow.y, flow.speed > 1.05 ? 1.9 : 1.3, 0, Math.PI * 2)
        context.fill()
      }
    }

    function step() {
      tick += 1
      const drift = tick * 0.0009
      for (const flow of flows) {
        const angle = noise(flow.x * 0.0014 + 17.3, flow.y * 0.0014 + drift * 4) * Math.PI * 4
        flow.px = flow.x
        flow.py = flow.y
        flow.x += Math.cos(angle) * flow.speed
        flow.y += Math.sin(angle) * flow.speed
        flow.life += 1
        const out =
          flow.x < -48 || flow.x > width + 48 || flow.y < -48 || flow.y > height + 48
        if (flow.life >= flow.max || out) {
          const next = spawn(false)
          flow.x = next.x
          flow.y = next.y
          flow.px = next.x
          flow.py = next.y
          flow.life = 0
          flow.max = next.max
          flow.speed = next.speed
          flow.tone = next.tone
        }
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
      draw()
    }

    function onVisibility() {
      paused = document.hidden
      if (paused) stop()
      else if (!motion.matches && visible) start()
    }

    function onMotion() {
      if (motion.matches) {
        stop()
        draw()
      } else if (!paused && visible) {
        start()
      }
    }

    build()
    draw()
    if (!motion.matches) start()

    const observer = new ResizeObserver(() => onResize())
    if (canvasEl.parentElement) observer.observe(canvasEl.parentElement)
    const viewport = new IntersectionObserver(
      (entries) => {
        visible = entries.some((entry) => entry.isIntersecting)
        if (!visible) stop()
        else if (!paused && !motion.matches) start()
      },
      { rootMargin: '120px' }
    )
    viewport.observe(canvasEl)

    window.addEventListener('resize', onResize)
    document.addEventListener('visibilitychange', onVisibility)
    motion.addEventListener('change', onMotion)

    return () => {
      stop()
      observer.disconnect()
      viewport.disconnect()
      window.removeEventListener('resize', onResize)
      document.removeEventListener('visibilitychange', onVisibility)
      motion.removeEventListener('change', onMotion)
      flows = []
      context.setTransform(1, 0, 0, 1, 0, 0)
      context.clearRect(0, 0, canvasEl.width, canvasEl.height)
    }
  }, [])

  return <canvas className="home-flow" ref={canvas} aria-hidden="true"/>
}
