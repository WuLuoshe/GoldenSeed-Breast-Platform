export type PatientAccount = { id: string; phone: string | null; demo: boolean }
export type Attachment = { id: string; name: string; mime: string }
export type Profile = {
  id?: string
  name: string
  age: number
  gender: string
  contact: string
  breastHistory: string
  symptoms: string
  smoking: string
  drinking: string
  family_history: string
  history: string
  selfDiagnosed: boolean
  diagnosisDate: string
  hospital: string
  consent: boolean
}
export type Report = {
  id: string
  created: string
  status: 'pending' | 'ai_done' | 'review_pending' | 'reviewed'
  files: Attachment[]
  symptoms: { duration: string; pain: string; description: string }
  simulated: boolean
  ai: null | {
    mode: string
    summary: string
    advice: string
    risk: string
    model: string
    regions: unknown[]
  }
  review: null | {
    doctor: string
    at: string
    opinion: string
    simulated: boolean
  }
}
export type Appointment = {
  id: string
  doctor: string
  slot: string
  status: string
  reason: string
  created: string
}
export type FollowupTask = {
  id: string
  title: string
  due: string
  doctor: string
  done: boolean
}
export type RecoveryLog = {
  id: string
  created: string
  pain: number
  eating: string
  upper_limb: string
  notes: string
  files: Attachment[]
  task: string | null
}
export type PatientMessage = {
  id: string
  created: string
  doctor: string
  text: string
  files: Attachment[]
  report: string | null
  direction: string
  status: string
  simulated: boolean
}
export type Clinical = {
  verified: boolean
  label: string
  doctor: string
  diagnosis: string
  plan: string
  progress: number
  events: { date: string; title: string }[]
}
export type PatientDashboard = {
  profile: Profile | null
  clinical: Clinical | null
  reports: Report[]
  appointments: Appointment[]
  tasks: FollowupTask[]
  logs: RecoveryLog[]
  messages: PatientMessage[]
  documents: {
    id: string
    created: string
    title: string
    category: string
    source: string
    files: Attachment[]
  }[]
  notifications: {
    id: string
    created: string
    title: string
    target: string
    read: boolean
  }[]
  favorites: { id: string; article: string }[]
  preferences: { reminders: boolean; consent?: boolean }
}
export type Doctor = {
  id: string
  name: string
  hospital: string
  department: string
  title: string
  specialty: string
  intro: string
}
export type Article = {
  id: string
  category: string
  title: string
  summary: string
  paragraphs: string[]
  source: string
  sourceName: string
}
export type PatientCatalog = {
  doctors: Doctor[]
  slots: string[]
  articles: Article[]
}
export class PatientApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message)
  }
}
export async function patientApi<T>(
  path: string,
  method = 'GET',
  body?: unknown
): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 20000)
  try {
    const response = await fetch('/api/patient' + path, {
      method,
      credentials: 'same-origin',
      signal: controller.signal,
      headers: method === 'GET' ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body)
    })
    const result = await response.json().catch(() => {
      throw new PatientApiError(
        '患者服务未启动或返回异常，请检查后台服务',
        response.status
      )
    })
    if (!response.ok)
      throw new PatientApiError(
        result.error || '操作未完成，请重试',
        response.status
      )
    return result.data as T
  } catch (error) {
    if (error instanceof PatientApiError) throw error
    throw new PatientApiError('连接患者服务失败，请检查网络或启动后台后重试', 0)
  } finally {
    clearTimeout(timeout)
  }
}
export const fileUrl = (id: string) =>
  '/api/patient/files/' + encodeURIComponent(id)
export const reportStatus = {
  pending: '待分析',
  ai_done: '模拟分析完成',
  review_pending: '待医生审核',
  reviewed: '已审核（演示）'
}
export const dateTime = (value: string) =>
  new Intl.DateTimeFormat('zh-CN', {
    dateStyle: 'medium',
    timeStyle: 'short'
  }).format(new Date(value))

export async function uploadPatientFile(
  file: File,
  imageOnly = false
): Promise<Attachment> {
  const allowed = imageOnly
    ? ['image/jpeg', 'image/png', 'image/webp']
    : ['image/jpeg', 'image/png', 'image/webp', 'application/pdf']
  if (!allowed.includes(file.type))
    throw new Error('请选择 JPEG、PNG、WebP 图片' + (imageOnly ? '' : '或 PDF'))
  if (!file.size || file.size > 5 * 1024 * 1024)
    throw new Error('文件需大于 0 且不超过 5 MB')
  if (file.type.startsWith('image/')) {
    const bitmap = await createImageBitmap(file).catch(() => {
      throw new Error('图片无法解码，请重新选择')
    })
    const valid =
      bitmap.width >= 320 &&
      bitmap.height >= 320 &&
      bitmap.width * bitmap.height <= 40000000
    if (!valid) {
      bitmap.close()
      throw new Error('图片短边至少 320 像素，且总像素不超过 4000 万')
    }
    // Photographic checks only. These do not assess anatomy or disease.
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 256
    const context = canvas.getContext('2d', { willReadFrequently: true })
    if (context) {
      context.drawImage(bitmap, 0, 0, 256, 256)
      const pixels = context.getImageData(0, 0, 256, 256).data
      const luminance = new Float32Array(256 * 256)
      let total = 0
      for (let i = 0; i < luminance.length; i++) {
        luminance[i] =
          0.2126 * pixels[i * 4] +
          0.7152 * pixels[i * 4 + 1] +
          0.0722 * pixels[i * 4 + 2]
        total += luminance[i]
      }
      let edgeSum = 0
      let edgeSquared = 0
      for (let y = 1; y < 255; y++) {
        for (let x = 1; x < 255; x++) {
          const i = y * 256 + x
          const edge =
            4 * luminance[i] -
            luminance[i - 1] -
            luminance[i + 1] -
            luminance[i - 256] -
            luminance[i + 256]
          edgeSum += edge
          edgeSquared += edge * edge
        }
      }
      const brightness = total / luminance.length
      const count = 254 * 254
      const edgeVariance = edgeSquared / count - (edgeSum / count) ** 2
      bitmap.close()
      if (brightness < 25)
        throw new Error('图片整体过暗，请在均匀光线下重新拍摄')
      if (brightness > 245)
        throw new Error('图片整体过亮，请减少曝光后重新拍摄')
      if (edgeVariance < 12)
        throw new Error('图片细节不足或可能失焦，请对准部位重新拍摄')
    } else bitmap.close()
  }
  const encoded = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsDataURL(file)
  })
  return patientApi('/files', 'POST', {
    name: file.name,
    mime: file.type,
    data: encoded
  })
}
