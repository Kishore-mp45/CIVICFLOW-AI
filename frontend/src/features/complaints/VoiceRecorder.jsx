import { MicIcon, SquareIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { UPLOAD_LIMITS } from '@/utils/uploadLimits'

/* What the server accepts, best first. Safari may only offer MP4. */
const FORMATS = [
  { mimeType: 'audio/webm;codecs=opus', extension: 'webm' },
  { mimeType: 'audio/webm', extension: 'webm' },
  { mimeType: 'audio/mp4', extension: 'm4a' },
]

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

/** Records from the microphone and hands the finished recording over as a File. */
export function VoiceRecorder({ onRecorded, onRecordingChange, disabled }) {
  const [state, setState] = useState('idle') // idle | starting | recording
  const [seconds, setSeconds] = useState(0)
  const [problem, setProblem] = useState(null)
  const recorder = useRef(null)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (recorder.current?.state === 'recording') recorder.current.stop()
    }
  }, [])

  useEffect(() => {
    if (state !== 'recording') return undefined
    const started = Date.now()
    const timer = setInterval(() => {
      const passed = Math.floor((Date.now() - started) / 1000)
      setSeconds(passed)
      if (passed >= UPLOAD_LIMITS.audio.maxSeconds - 1) recorder.current?.stop()
    }, 250)
    return () => clearInterval(timer)
  }, [state])

  async function start() {
    setProblem(null)
    const format = FORMATS.find((f) => window.MediaRecorder?.isTypeSupported(f.mimeType))
    if (!format || !navigator.mediaDevices?.getUserMedia) {
      setProblem('This browser cannot record here. Add a recording file instead.')
      return
    }
    setState('starting')
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      setState('idle')
      setProblem('The microphone could not be used. Allow it in the browser, or add a file.')
      return
    }
    const release = () => stream.getTracks().forEach((track) => track.stop())
    if (!mounted.current) return release()

    const chunks = []
    const active = new window.MediaRecorder(stream, { mimeType: format.mimeType })
    active.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data)
    }
    active.onstop = () => {
      release()
      if (!mounted.current) return
      setState('idle')
      onRecordingChange(false)
      if (chunks.length === 0) return setProblem('Nothing was recorded. Please try again.')
      const type = format.mimeType.split(';')[0]
      const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')
      onRecorded(new File(chunks, `voice-${stamp}.${format.extension}`, { type }))
    }
    recorder.current = active
    active.start()
    setSeconds(0)
    setState('recording')
    onRecordingChange(true)
  }

  return (
    <div className="flex flex-col items-start gap-2">
      {state === 'recording' ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" variant="destructive" onClick={() => recorder.current?.stop()}>
            <SquareIcon aria-hidden="true" data-icon="inline-start" />
            Stop recording
          </Button>
          <span role="status" className="text-sm">
            Recording…
          </span>
          <span className="text-sm text-muted-foreground tabular-nums">
            {clock(seconds)} / {clock(UPLOAD_LIMITS.audio.maxSeconds)}
          </span>
        </div>
      ) : (
        <Button
          type="button"
          variant="outline"
          onClick={start}
          disabled={disabled || state === 'starting'}
        >
          <MicIcon aria-hidden="true" data-icon="inline-start" />
          Record now
        </Button>
      )}
      {problem ? (
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      ) : null}
    </div>
  )
}
