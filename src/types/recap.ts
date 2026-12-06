export interface RecapStatus {
  tts_configured: boolean
  gemini_configured: boolean
  sandbox_configured: boolean
}

export interface CropBox {
  x: number
  y: number
  w: number
  h: number
}

export interface CropPanel {
  page_index: number
  image_url: string
  image_headers: Record<string, string>
  crops: CropBox[]
}

export interface RecapSegment {
  index: number
  narration: string
  panel: number
}

export interface RecapJob {
  id: string
  kind: 'ocr' | 'render'
  status: 'queued' | 'processing' | 'done' | 'failed'
  progress: number
  source_id: string
  chapter_id: string
  manga_title: string
  chapter_label: string
  direction: 'rtl' | 'ltr'
  voice_id: string | null
  result: RecapJobResult | null
  error: string | null
  created_at: string
  updated_at: string
}

export interface RecapJobResult {
  segments?: RecapSegment[]
  panels?: CropPanel[]
  direction?: 'rtl' | 'ltr'
  video?: {
    pathname: string
    url: string
    size: number
    duration_seconds: number | null
    width: number
    height: number
  }
  segment_count?: number
}

export interface RecapVoice {
  id: string
  name: string | null
  gender: string | null
  language: string | null
  use_case: string | null
  preview_url: string | null
}
