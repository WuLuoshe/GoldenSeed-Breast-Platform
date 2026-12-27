import { useEffect, useRef } from 'react'
import '../../styles/home-backdrop.css'

type Particle = { x:number; y:number; r:number; vx:number; vy:number; alpha:number; depth:number }
const wrap = (value:number, size:number) => ((value % size) + size) % size

// 一张视口大小的画布贯穿首页，滚动持续改变粒子位置，越界粒子循环补入。
export default function HomeBackdrop() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const element = canvas.current
    const surface = element?.getContext('2d')
    if (!element || !surface) return
    const canvasEl = element
    const ctx = surface
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    const host = canvasEl.parentElement!
    let width=1, height=1, frame=0, lastTime=0, phase=0
    let scrollTarget=window.scrollY, scrollPosition=scrollTarget
    let tone=0, targetTone=0, visible=true
    let particles:Particle[]=[]

    function measure() {
      scrollTarget=window.scrollY
      const bounds=host.getBoundingClientRect()
      const heroHeight=host.querySelector('.home-act-hero')?.getBoundingClientRect().height || height
      targetTone=Math.max(0,Math.min(1,scrollTarget/Math.max(1,heroHeight-height*.35)))
      const top=Math.max(0,Math.min(height,bounds.top))
      const bottom=Math.max(0,Math.min(height,height-bounds.bottom))
      canvasEl.style.clipPath=`inset(${top}px 0 ${bottom}px)`
      visible=top+bottom<height
    }
    function build() {
      const previousWidth=width, previousHeight=height
      width=window.innerWidth
      height=window.innerHeight
      const ratio=Math.min(window.devicePixelRatio || 1,1.6)
      canvasEl.width=Math.round(width*ratio)
      canvasEl.height=Math.round(height*ratio)
      ctx.setTransform(ratio,0,0,ratio,0,0)
      const count=Math.max(width<=700 ? 160 : 380,Math.min(800,Math.round(width*height/2300)))
      particles=Array.from({length:count},(_,i)=>{
        const old=particles[i]
        if(old) return {...old,x:old.x*width/previousWidth,y:old.y*height/previousHeight}
        const glow=Math.random()<.07
        return {x:Math.random()*width,y:Math.random()*height,r:glow ? 6+Math.random()*6 : 1.2+Math.random()*2.2,
          vx:(Math.random()-.5)*.16,vy:(Math.random()-.5)*.16,alpha:glow ? .08 : .2+Math.random()*.27,depth:.32+Math.random()*.4}
      })
      measure()
      draw()
    }
    function draw() {
      ctx.clearRect(0,0,width,height)
      // 从首屏蓝色粒子平滑过渡到深蓝章节上的浅蓝粒子。
      const rgb=[67+(211-67)*tone,123+(231-123)*tone,205+(255-205)*tone].map(Math.round).join(',')
      const offset=motion.matches ? 0 : scrollPosition
      for(const particle of particles) {
        const y=wrap(particle.y-offset*particle.depth+24,height+48)-24
        ctx.fillStyle=`rgba(${rgb},${particle.alpha*(1-tone*.48)})`
        ctx.beginPath()
        ctx.arc(particle.x,y,particle.r,0,Math.PI*2)
        ctx.fill()
      }
      for(let line=0;line<2;line++) {
        const baseline=height*(.56+line*.18)-Math.sin(offset/900+line)*height*.1
        const gradient=ctx.createLinearGradient(0,0,width,0)
        gradient.addColorStop(0,`rgba(${rgb},0)`)
        gradient.addColorStop(.3,`rgba(${rgb},${.3-tone*.14})`)
        gradient.addColorStop(.75,`rgba(${rgb},${.26-tone*.14})`)
        gradient.addColorStop(1,`rgba(${rgb},0)`)
        ctx.strokeStyle=gradient
        ctx.lineWidth=1.6
        ctx.beginPath()
        for(let x=0;x<=width+8;x+=8) {
          const y=baseline+Math.sin(x/width*Math.PI*(2.2+line*.7)+phase+line+offset/1300)*(32+line*18)
          if(x===0) ctx.moveTo(x,y)
          else ctx.lineTo(x,y)
        }
        ctx.stroke()
      }
    }
    function loop(now:number) {
      frame=0
      if(document.hidden || !visible || motion.matches) return
      const step=Math.min(2,(now-(lastTime || now))/16.67)
      lastTime=now
      scrollPosition+=(scrollTarget-scrollPosition)*.18
      tone+=(targetTone-tone)*.08
      phase+=.004*step
      for(const particle of particles) {
        particle.x=wrap(particle.x+particle.vx*step,width)
        particle.y=wrap(particle.y+particle.vy*step,height+48)
      }
      draw()
      frame=requestAnimationFrame(loop)
    }
    function stop() { if(frame) cancelAnimationFrame(frame); frame=0; lastTime=0 }
    function sync() {
      measure()
      if(document.hidden || !visible || motion.matches) {
        stop()
        tone=targetTone
        draw()
      } else if(!frame) frame=requestAnimationFrame(loop)
    }
    function resize() { build(); sync() }
    build()
    sync()
    const observer=new ResizeObserver(measure)
    observer.observe(host)
    window.addEventListener('scroll',sync,{passive:true})
    window.addEventListener('resize',resize)
    document.addEventListener('visibilitychange',sync)
    motion.addEventListener('change',sync)
    return () => {
      stop()
      observer.disconnect()
      window.removeEventListener('scroll',sync)
      window.removeEventListener('resize',resize)
      document.removeEventListener('visibilitychange',sync)
      motion.removeEventListener('change',sync)
    }
  },[])
  return <canvas className="home-backdrop" ref={canvas} aria-hidden="true" />
}
