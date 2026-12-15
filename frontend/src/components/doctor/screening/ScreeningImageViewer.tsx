import { useState } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'
import { ArrowLeft, ArrowRight, MagnifyingGlassMinus, MagnifyingGlassPlus, SquaresFour } from '@phosphor-icons/react'
import { screeningImageSourceLabels } from '../../../data/screeningDemo'
import type { ScreeningImageAsset } from '../../../data/screeningDemo'
import { formatDateTime } from '../../../services/patientCenterModel'

const MIN_SCALE = 1
const MAX_SCALE = 3

// 原生能力实现的简单查看器：切换、放大、缩小、适应窗口；不引入第三方依赖。
// 原始影像视图只读：任何标注或预测框都不叠加在本组件上（医学数据边界 2）。
export default function ScreeningImageViewer({ images }: { images: readonly ScreeningImageAsset[] }) {
  const [index, setIndex] = useState(0)
  const [scale, setScale] = useState(1)
  const [failed, setFailed] = useState(false)
  const current = images[index]

  function show(next: number) {
    setIndex(next)
    setScale(1)
    setFailed(false)
  }

  function onKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key === 'ArrowLeft' && index > 0) show(index - 1)
    if (event.key === 'ArrowRight' && index < images.length - 1) show(index + 1)
  }

  if (images.length === 0) {
    return (
      <div className="dw-sc__viewer-stage">
        <p className="dw-sc__viewer-fallback">该记录没有影像资料；本原型不生成假病灶图。</p>
      </div>
    )
  }

  return (
    <div className="dw-sc__viewer">
      <div className="dw-sc__viewer-stage" role="group" aria-label="影像查看器，可用左右方向键切换" onKeyDown={onKeyDown} tabIndex={0}>
        {failed ? (
          <p className="dw-sc__viewer-fallback">影像加载失败：本原型仅保留演示占位，不生成假病灶图。</p>
        ) : (
          <img
            className="dw-sc__viewer-img"
            src={current.src}
            alt={`演示乳腺影像 ${current.fileName}`}
            style={{ transform: `scale(${scale})` }}
            onError={() => setFailed(true)}
          />
        )}
      </div>

      <div className="dw-sc__viewer-bar">
        <button type="button" className="icon-button" aria-label="上一张" disabled={index === 0} onClick={() => show(index - 1)}>
          <ArrowLeft size={18} aria-hidden="true" />
        </button>
        <button type="button" className="icon-button" aria-label="下一张" disabled={index === images.length - 1} onClick={() => show(index + 1)}>
          <ArrowRight size={18} aria-hidden="true" />
        </button>
        <button type="button" className="icon-button dw-sc__viewer-zoom-in" aria-label="放大" disabled={scale >= MAX_SCALE} onClick={() => setScale(value => Math.min(MAX_SCALE, value + 0.5))}>
          <MagnifyingGlassPlus size={18} aria-hidden="true" />
        </button>
        <button type="button" className="icon-button dw-sc__viewer-zoom-out" aria-label="缩小" disabled={scale <= MIN_SCALE} onClick={() => setScale(value => Math.max(MIN_SCALE, value - 0.5))}>
          <MagnifyingGlassMinus size={18} aria-hidden="true" />
        </button>
        <button type="button" className="icon-button dw-sc__viewer-fit" aria-label="适应窗口" onClick={() => setScale(1)}>
          <SquaresFour size={18} aria-hidden="true" />
        </button>
        <span className="dw-sc__viewer-count">{index + 1} / {images.length}</span>
      </div>

      {images.length > 1 && (
        <div className="dw-sc__viewer-thumbs">
          {images.map((image, position) => (
            <button
              type="button"
              className="dw-sc__viewer-thumb"
              key={image.id}
              aria-current={position === index}
              aria-label={`查看第 ${position + 1} 张 ${image.fileName}`}
              onClick={() => show(position)}
            >
              <img src={image.src} alt="" />
            </button>
          ))}
        </div>
      )}

      <p className="dw-sc__viewer-meta">
        <span>来源：{screeningImageSourceLabels[current.source]}</span>
        <span>采集：{formatDateTime(current.captureTime)}</span>
        <span>文件：{current.fileName}</span>
      </p>
    </div>
  )
}
