import { useEffect, useRef, useState, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { CheckCircle, Mic, MicOff, Send, Wifi, WifiOff, Loader, AlertTriangle, HelpCircle, Volume2 } from 'lucide-react'
import { interviewWsClient } from '../../lib/wsClient'
import { useWsStore } from '../../stores/wsStore'
import { Button } from '../../components/ui/Button'

const SECTIONS = [
  'INTRODUCTION',
  'PROJECT',
  'TECHNICAL',
  'CODING',
  'SYSTEM_DESIGN',
  'BEHAVIOURAL',
] as const

type Section = (typeof SECTIONS)[number]

interface QuestionDeliverData {
  question_id: string
  text: string
  section: Section
  question_type: string
  language?: string
  problem_title?: string
}

interface TimerData {
  remaining_seconds: number
  elapsed_seconds: number
}

interface FollowUpData {
  question_id: string
  text: string
  parent_question_id: string
}

interface QaPair {
  question: string
  answer: string
}

function formatSeconds(secs: number): string {
  const m = Math.floor(Math.max(0, secs) / 60)
  const s = Math.max(0, secs) % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function formatSectionName(sec: string): string {
  return sec.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

function wordCount(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0
}

function ConnectionBadge({ status }: { status: string }) {
  if (status === 'connected') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full bg-green-100 text-green-700">
        <Wifi className="w-3.5 h-3.5" aria-hidden="true" />
        Connected
      </span>
    )
  }
  if (status === 'connecting') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full bg-yellow-100 text-yellow-700 animate-pulse">
        <Loader className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
        Reconnecting…
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full bg-red-100 text-red-700">
      <WifiOff className="w-3.5 h-3.5" aria-hidden="true" />
      Disconnected
    </span>
  )
}

const FOCUSABLE = 'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])'

function ConfirmEndDialog({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<Element | null>(null)

  useEffect(() => {
    // Capture trigger element so focus can be restored when dialog closes
    triggerRef.current = document.activeElement
    const first = dialogRef.current?.querySelector<HTMLElement>(FOCUSABLE)
    first?.focus()

    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') { onCancel(); return }
      if (e.key !== 'Tab') return
      const els = Array.from(dialogRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])
      if (!els.length) return
      const firstEl = els[0], lastEl = els[els.length - 1]
      if (e.shiftKey ? document.activeElement === firstEl : document.activeElement === lastEl) {
        e.preventDefault()
        ;(e.shiftKey ? lastEl : firstEl).focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      if (triggerRef.current instanceof HTMLElement) triggerRef.current.focus()
    }
  }, [onCancel])

  return (
    <div
      ref={dialogRef}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="end-dialog-title"
    >
      <div className="bg-white rounded-2xl shadow-xl border border-red-100 p-8 max-w-sm w-full mx-4">
        <div className="flex justify-center mb-4">
          <AlertTriangle className="w-12 h-12 text-red-400" aria-hidden="true" />
        </div>
        <h2 id="end-dialog-title" className="text-lg font-bold text-gray-900 text-center mb-2">
          End this interview?
        </h2>
        <p className="text-sm text-gray-500 text-center mb-6">
          This cannot be undone. Your answers so far will be submitted for evaluation.
        </p>
        <div className="flex gap-3">
          <Button variant="ghost" className="flex-1" onClick={onCancel}>
            Keep going
          </Button>
          <Button variant="danger" className="flex-1" onClick={onConfirm}>
            End interview
          </Button>
        </div>
      </div>
    </div>
  )
}

export default function InterviewPage() {
  const { id: attemptId = '' } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const wsStatus = useWsStore((s) => s.status)

  const [currentQuestion, setCurrentQuestion] = useState<QuestionDeliverData | null>(null)
  const [activeQuestionId, setActiveQuestionId] = useState<string | null>(null)
  const [currentSection, setCurrentSection] = useState<Section>('INTRODUCTION')
  const [followUps, setFollowUps] = useState<FollowUpData[]>([])
  const [thread, setThread] = useState<QaPair[]>([])
  const [overallRemaining, setOverallRemaining] = useState<number>(0)
  const [sectionRemaining, setSectionRemaining] = useState<number>(0)
  const [response, setResponse] = useState('')
  const [codeResponse, setCodeResponse] = useState('')
  const [isRecording, setIsRecording] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [clarification, setClarification] = useState<string | null>(null)
  const [clarificationPending, setClarificationPending] = useState(false)
  const [showClarification, setShowClarification] = useState(false)
  const [terminalClose, setTerminalClose] = useState<{ code: number; reason: string } | null>(null)
  const [isComplete, setIsComplete] = useState(false)
  const [isTranscribing, setIsTranscribing] = useState(false)
  const [isWaitingForLLM, setIsWaitingForLLM] = useState(false)
  const [reconnectedMsg, setReconnectedMsg] = useState(false)
  const [showEndConfirm, setShowEndConfirm] = useState(false)

  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const mediaStreamRef = useRef<MediaStream | null>(null)
  const transcriptionWsRef = useRef<WebSocket | null>(null)
  const threadEndRef = useRef<HTMLDivElement>(null)
  const reconnectedTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const silenceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const silenceRafRef = useRef<number | null>(null)
  // Track the last delivered question_id to detect re-deliveries (reconnect)
  // and avoid wiping the user's draft response.
  const lastDeliveredQIdRef = useRef<string | null>(null)
  const pendingSubmissionRef = useRef<{ questionId: string; question: string; answer: string } | null>(null)

  const speak = (text: string) => {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const utt = new SpeechSynthesisUtterance(text)
    utt.rate = 0.95
    utt.pitch = 1
    utt.onstart = () => setIsSpeaking(true)
    utt.onend = () => setIsSpeaking(false)
    utt.onerror = () => setIsSpeaking(false)
    window.speechSynthesis.speak(utt)
  }

  const stopSpeaking = () => {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    setIsSpeaking(false)
  }

  const isLowTime = overallRemaining > 0 && overallRemaining < 60
  const isCriticalTime = overallRemaining > 0 && overallRemaining < 30
  const isCoding = currentQuestion?.question_type === 'CODING'
  const latestFollowUp = followUps[followUps.length - 1]

  useEffect(() => {
    if (!attemptId) return
    // Authentication uses the HTTP-only access_token cookie sent automatically by the browser.
    interviewWsClient.connect(attemptId)
    return () => {
      interviewWsClient.disconnect()
      window.speechSynthesis?.cancel()
      // Stop active voice recording resources
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop()
      }
      transcriptionWsRef.current?.close()
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop())
      if (silenceRafRef.current !== null) cancelAnimationFrame(silenceRafRef.current)
      if (silenceTimerRef.current !== null) clearTimeout(silenceTimerRef.current)
      audioContextRef.current?.close()
      // Clear any pending reconnect notification timer
      if (reconnectedTimerRef.current !== null) {
        clearTimeout(reconnectedTimerRef.current)
      }
    }
  }, [attemptId])

  useEffect(() => {
    const offQuestion = interviewWsClient.on('QUESTION_DELIVER', (data) => {
      const q = data as QuestionDeliverData
      const isRedelivery = lastDeliveredQIdRef.current === q.question_id
      lastDeliveredQIdRef.current = q.question_id
      setIsWaitingForLLM(false)
      if (pendingSubmissionRef.current && pendingSubmissionRef.current.questionId !== q.question_id) {
        pendingSubmissionRef.current = null
      }
      setCurrentQuestion(q)
      setActiveQuestionId(q.question_id)
      if (!isRedelivery) {
        // New question — reset draft and history. Skip reset on re-delivery
        // (reconnect) so the user's in-progress response is preserved.
        setFollowUps([])
        setResponse('')
        setCodeResponse('')
        setThread([])
        setClarification(null)
        setClarificationPending(false)
        setShowClarification(false)
        speak(q.text)
      }
      interviewWsClient.send('QUESTION_DELIVERED_ACK', { question_id: q.question_id })
    })
    const offSection = interviewWsClient.on('SECTION_TRANSITION', (data) => {
      const d = data as { to_section: Section }
      setCurrentSection(d.to_section)
    })
    const offFollowUp = interviewWsClient.on('FOLLOW_UP', (data) => {
      const d = data as FollowUpData
      setIsWaitingForLLM(false)
      const pending = pendingSubmissionRef.current
      if (pending) {
        setThread((prev) => [...prev, { question: pending.question, answer: pending.answer }])
        pendingSubmissionRef.current = null
        setResponse('')
        setCodeResponse('')
      }
      setFollowUps((prev) => [...prev, d])
      // Track the follow-up's question_id so the response is recorded against
      // the correct question, not the parent.
      setActiveQuestionId(d.question_id)
      speak(d.text)
    })
    const offComplete = interviewWsClient.on('INTERVIEW_COMPLETE', () => {
      setIsWaitingForLLM(false)
      pendingSubmissionRef.current = null
      setIsComplete(true)
    })
    const offTimer = interviewWsClient.on('TIMER_UPDATE', (data) => {
      const d = data as TimerData
      setOverallRemaining(d.remaining_seconds ?? 0)
      setSectionRemaining(0) // server sends no per-section timer
    })
    const offError = interviewWsClient.on('ERROR', (data) => {
      const d = data as { code?: string; message: string }
      setIsWaitingForLLM(false)
      if (d.code === 'RESPONSE_RECORD_FAILED') pendingSubmissionRef.current = null
      setErrorMsg(d.message)
    })
    const offReconnected = interviewWsClient.on('RECONNECTED', () => {
      setReconnectedMsg(true)
      if (reconnectedTimerRef.current !== null) clearTimeout(reconnectedTimerRef.current)
      reconnectedTimerRef.current = setTimeout(() => {
        setReconnectedMsg(false)
        reconnectedTimerRef.current = null
      }, 3000)
    })
    const offClose = interviewWsClient.on('__CLOSE__', (data) => {
      const d = data as { code: number; reason: string }
      setTerminalClose(d)
    })
    const offClarification = interviewWsClient.on('CLARIFICATION', (data) => {
      const d = data as { text: string }
      setClarification(d.text)
      setClarificationPending(false)
      setShowClarification(true)
      speak(d.text)
    })
    return () => {
      offQuestion(); offSection(); offFollowUp(); offComplete()
      offTimer(); offError(); offReconnected(); offClose(); offClarification()
    }
  }, [])

  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === 'hidden')
        interviewWsClient.send('PROCTORING_EVENT', { event_subtype: 'tab_switch' })
    }
    const onFullscreen = () => {
      if (!document.fullscreenElement)
        interviewWsClient.send('PROCTORING_EVENT', { event_subtype: 'fullscreen_exit' })
    }
    const onCopyPaste = () => interviewWsClient.send('PROCTORING_EVENT', { event_subtype: 'copy_paste' })
    document.addEventListener('visibilitychange', onVisibility)
    document.addEventListener('fullscreenchange', onFullscreen)
    document.addEventListener('copy', onCopyPaste)
    document.addEventListener('paste', onCopyPaste)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      document.removeEventListener('fullscreenchange', onFullscreen)
      document.removeEventListener('copy', onCopyPaste)
      document.removeEventListener('paste', onCopyPaste)
    }
  }, [])

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [thread, followUps])

  // Any time the active question changes (new delivery or follow-up), clear the
  // LLM-waiting flag. This is a safety net in case the event handler fires
  // before the state setter from the event loop resolves (e.g. after hot-reload).
  useEffect(() => {
    setIsWaitingForLLM(false)
  }, [activeQuestionId])

  const handleSubmitResponse = useCallback(() => {
    if (!currentQuestion || !activeQuestionId) return
    const answer = isCoding ? codeResponse : response
    if (!answer.trim()) return

    const sent = isCoding
      ? interviewWsClient.send('CODE_SUBMIT', {
          question_id: activeQuestionId,
          code: codeResponse,
          language: currentQuestion.language,
        })
      : interviewWsClient.send('RESPONSE_SUBMIT', {
          question_id: activeQuestionId,
          response_text: answer,
        })

    if (!sent) {
      setErrorMsg('Connection unavailable. Your answer is preserved; reconnect before submitting.')
      setIsWaitingForLLM(false)
      return
    }

    // Keep the draft until the server sends a follow-up, next question, or
    // completion event. A dropped socket must never silently erase an answer.
    pendingSubmissionRef.current = {
      questionId: activeQuestionId,
      question: currentQuestion.text,
      answer,
    }
    setIsWaitingForLLM(true)
  }, [currentQuestion, activeQuestionId, isCoding, response, codeResponse])

  // Cmd/Ctrl+Enter to submit
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault()
        handleSubmitResponse()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [handleSubmitResponse])

  const stopRecording = useCallback(() => {
    // Cancel silence-detection loop
    if (silenceRafRef.current !== null) {
      cancelAnimationFrame(silenceRafRef.current)
      silenceRafRef.current = null
    }
    if (silenceTimerRef.current !== null) {
      clearTimeout(silenceTimerRef.current)
      silenceTimerRef.current = null
    }
    audioContextRef.current?.close()
    audioContextRef.current = null

    const mr = mediaRecorderRef.current
    if (mr && mr.state !== 'inactive') {
      // onstop fires after all ondataavailable callbacks complete.
      // Send ~400ms of silence before END so VAD's trailing-silence detector
      // closes the last speech segment (without it, the final words are dropped).
      mr.onstop = () => {
        const tws = transcriptionWsRef.current
        if (tws && tws.readyState === WebSocket.OPEN) {
          // Small delay to ensure the final WebM cluster is delivered before END.
          // Trailing silence padding is handled server-side (transcriber.py).
          setTimeout(() => tws.send('END'), 80)
        }
        mediaStreamRef.current?.getTracks().forEach((t) => t.stop())
        mediaStreamRef.current = null
      }
      mr.stop()
      setIsTranscribing(true)
    }
    setIsRecording(false)
  }, [])

  const handleToggleRecording = async () => {
    if (isRecording) {
      stopRecording()
      return
    }
    // Cancel AI speech before recording — candidate interrupts the interviewer.
    stopSpeaking()
    if (!navigator.mediaDevices) return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      mediaStreamRef.current = stream
      const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' })
      mediaRecorderRef.current = mr

      // Close any previous transcription WS before opening a new one
      transcriptionWsRef.current?.close()
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const tws = new WebSocket(`${proto}//${window.location.host}/transcription/ws/transcribe`)
      transcriptionWsRef.current = tws
      tws.binaryType = 'arraybuffer'

      // Buffer chunks that arrive before the WebSocket is open (common over ngrok
      // where the upgrade round-trip can exceed the first 250ms MediaRecorder slice).
      const pendingChunks: Blob[] = []
      tws.onopen = () => {
        for (const chunk of pendingChunks) tws.send(chunk)
        pendingChunks.length = 0
      }

      tws.onmessage = (evt) => {
        clearTimeout(transcriptionTimeout)
        setIsTranscribing(false)
        try {
          const msg = JSON.parse(evt.data as string) as { type: string; text?: string; detail?: string }
          if (msg.type === 'transcription' && msg.text) {
            setResponse((prev) => (prev ? `${prev} ${msg.text}` : (msg.text ?? '')))
            // Close after a successful transcription — keeps the WS from sitting
            // idle until the server fires its 300 s idle-timeout error.
            tws.close(1000)
          } else if (msg.type === 'error') {
            // "idle timeout" fires when the WS has been silent after a completed
            // transcription — not a real error, log and ignore.
            if (msg.detail === 'idle timeout') {
              console.debug('[transcription] idle timeout — WS closed by server after inactivity')
              return
            }
            setErrorMsg(`Transcription error: ${msg.detail ?? msg.text ?? 'unknown'}`)
          }
        } catch {
          // ignore malformed frames
        }
      }
      tws.onerror = () => {
        clearTimeout(transcriptionTimeout)
        setIsTranscribing(false)
        setErrorMsg('Voice transcription unavailable.')
      }
      tws.onclose = (evt) => {
        // If we're still waiting for a transcript when the WS closes unexpectedly
        // (server drop, ngrok timeout, clean close without a message), reset the
        // spinner so the user isn't stuck forever.
        if (evt.code !== 1000) {
          setIsTranscribing(false)
          setErrorMsg('Transcription connection lost. Please try again.')
        }
      }
      // Safety timeout: if transcription takes >15s, unblock the UI
      const transcriptionTimeout = setTimeout(() => {
        setIsTranscribing((cur) => {
          if (cur) setErrorMsg('Transcription timed out. Please try again.')
          return false
        })
      }, 15_000)

      mr.ondataavailable = (evt) => {
        if (evt.data.size > 0) {
          if (tws.readyState === WebSocket.OPEN) {
            tws.send(evt.data)
          } else if (tws.readyState === WebSocket.CONNECTING) {
            pendingChunks.push(evt.data)
          }
        }
      }
      mr.start(250)
      setIsRecording(true)

      // Silence detection: auto-stop after 2s of silence (RMS below threshold)
      const ctx = new AudioContext()
      audioContextRef.current = ctx
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 1024
      ctx.createMediaStreamSource(stream).connect(analyser)
      const buf = new Float32Array(analyser.fftSize)
      const SILENCE_THRESHOLD = 0.01  // RMS below this = silent
      const SILENCE_DURATION_MS = 3000

      let silenceStart: number | null = null
      // Don't trigger auto-stop in the first second (avoid instant-stop on click)
      const startedAt = Date.now()

      const checkSilence = () => {
        analyser.getFloatTimeDomainData(buf)
        const rms = Math.sqrt(buf.reduce((sum, v) => sum + v * v, 0) / buf.length)
        const now = Date.now()

        if (rms < SILENCE_THRESHOLD) {
          if (silenceStart === null) silenceStart = now
          if (now - startedAt > 1000 && now - silenceStart >= SILENCE_DURATION_MS) {
            stopRecording()
            return
          }
        } else {
          silenceStart = null
        }
        silenceRafRef.current = requestAnimationFrame(checkSilence)
      }
      silenceRafRef.current = requestAnimationFrame(checkSilence)
    } catch {
      setErrorMsg('Microphone access denied. Please allow microphone permissions.')
    }
  }

  if (terminalClose) {
    const isExpired = terminalClose.code === 4002
    const isKicked = terminalClose.code === 4000
    const title = isExpired
      ? 'Session Expired'
      : isKicked
      ? 'Connected from Another Tab'
      : 'Connection Error'
    const body = isExpired
      ? 'This interview session has expired or was cancelled. You can return to your dashboard to start a new interview.'
      : isKicked
      ? 'This interview is now active in another browser tab. Close the other tab to continue here, or return to your dashboard.'
      : 'An unexpected error ended this interview session. Please return to your dashboard.'
    return (
      <div className="min-h-screen bg-blue-50 flex items-center justify-center">
        <div className="bg-white rounded-2xl shadow-xl border border-red-100 p-12 text-center max-w-md mx-4">
          <div className="flex justify-center mb-4">
            <AlertTriangle className="w-16 h-16 text-red-400" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900 mb-2">{title}</h1>
          <p className="text-gray-500 mb-8">{body}</p>
          <Button size="lg" className="rounded-full w-full" onClick={() => navigate('/student')}>
            Back to Dashboard
          </Button>
        </div>
      </div>
    )
  }

  if (isComplete) {
    return (
      <div className="min-h-screen bg-blue-50 flex items-center justify-center">
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-12 text-center max-w-md">
          <div className="flex justify-center mb-4">
            <CheckCircle className="w-16 h-16 text-green-500" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-bold text-blue-900 dark:text-blue-200 mb-2">Interview Complete</h1>
          <p className="text-gray-500 mb-8">
            Your interview has been submitted. Your report will be ready shortly.
          </p>
          <Button size="lg" className="rounded-full w-full" onClick={() => navigate(`/student/reports/${attemptId}`)}>
            View Report
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-blue-50">
      {showEndConfirm && (
        <ConfirmEndDialog
          onConfirm={() => {
            if (interviewWsClient.send('INTERVIEW_COMPLETE_REQUEST', {})) {
              setShowEndConfirm(false)
            } else {
              setErrorMsg('Connection unavailable. Reconnect before ending the interview.')
            }
          }}
          onCancel={() => setShowEndConfirm(false)}
        />
      )}

      {/* Top bar */}
      <div className="bg-white border-b border-blue-100 px-4 md:px-6 py-3 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <span className="text-sm font-semibold text-blue-900 dark:text-blue-200 whitespace-nowrap">Interview</span>
          <ConnectionBadge status={wsStatus} />
          {reconnectedMsg && (
            <span className="text-xs text-green-600 font-medium hidden sm:inline">Reconnected ✓</span>
          )}
        </div>

        {/* Compact timers in header for mobile */}
        <div className="flex items-center gap-3 md:hidden">
          <span
            className={`text-sm font-mono font-bold tabular-nums ${
              isCriticalTime ? 'text-red-600 animate-pulse' : isLowTime ? 'text-orange-500' : 'text-blue-900 dark:text-blue-200'
            }`}
            aria-live="polite"
            aria-label={`Overall time remaining: ${formatSeconds(overallRemaining)}`}
          >
            {formatSeconds(overallRemaining)}
          </span>
        </div>

        <Button
          variant="danger"
          size="sm"
          className="rounded-full flex-shrink-0"
          onClick={() => setShowEndConfirm(true)}
        >
          End Interview
        </Button>
      </div>

      {/* Low-time warning banner */}
      {isLowTime && (
        <div
          role="alert"
          className={`mx-4 md:mx-6 mt-3 p-3 rounded-xl text-sm font-medium flex items-center gap-2 ${
            isCriticalTime
              ? 'bg-red-600 text-white animate-pulse'
              : 'bg-orange-100 text-orange-800 border border-orange-200'
          }`}
        >
          <AlertTriangle className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
          {isCriticalTime
            ? `Less than 30 seconds remaining — wrap up now!`
            : `Less than 1 minute remaining`}
        </div>
      )}

      {errorMsg && (
        <div
          className="mx-4 md:mx-6 mt-3 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700 flex items-center justify-between"
          role="alert"
        >
          {errorMsg}
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="ml-4 text-red-400 hover:text-red-600 text-lg leading-none"
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      <div className="flex flex-col-reverse lg:flex-row gap-5 p-4 md:p-6">
        {/* Left sidebar — shown below content on mobile, beside on desktop */}
        <aside className="w-full lg:w-56 flex-shrink-0 space-y-4">
          {/* Section stepper */}
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-5">
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-500 mb-4">Progress</p>
            <ol className="space-y-2.5">
              {SECTIONS.map((sec, i) => {
                const idx = SECTIONS.indexOf(currentSection)
                const done = i < idx
                const active = sec === currentSection
                return (
                  <li key={sec} className="flex items-center gap-3">
                    <div
                      className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 transition-colors ${
                        done ? 'bg-green-500 text-white' : active ? 'bg-blue-600 text-white ring-4 ring-blue-100' : 'bg-slate-100 text-slate-400'
                      }`}
                      aria-current={active ? 'step' : undefined}
                    >
                      {done ? '✓' : i + 1}
                    </div>
                    <span className={`text-xs font-medium ${active ? 'text-blue-900 dark:text-blue-200' : done ? 'text-green-700' : 'text-slate-400'}`}>
                      {formatSectionName(sec)}
                    </span>
                  </li>
                )
              })}
            </ol>
          </div>

          {/* Timers — hidden on mobile (shown in header instead) */}
          <div className="hidden md:block bg-blue-800 rounded-2xl shadow-sm p-5 text-white">
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-300 mb-2">Overall</p>
            <p
              className={`text-3xl font-bold font-mono tabular-nums transition-colors ${
                isCriticalTime ? 'text-red-300 animate-pulse' : isLowTime ? 'text-orange-300' : 'text-white'
              }`}
              data-testid="overall-timer"
              aria-live="polite"
              aria-label={`Overall time remaining: ${formatSeconds(overallRemaining)}`}
            >
              {formatSeconds(overallRemaining)}
            </p>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-300 mt-4 mb-2">Section</p>
            <p
              className="text-xl font-bold font-mono tabular-nums text-blue-100"
              data-testid="section-timer"
              aria-live="polite"
              aria-label={`Section time remaining: ${formatSeconds(sectionRemaining)}`}
            >
              {formatSeconds(sectionRemaining)}
            </p>
          </div>
        </aside>

        {/* Main content */}
        <main className="flex-1 space-y-4 min-w-0">
          {/* Current question */}
          {currentQuestion ? (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
              <div className="flex items-center gap-2 mb-3 flex-wrap">
                <span className="bg-blue-100 text-blue-700 text-xs font-semibold px-3 py-1 rounded-full">
                  {formatSectionName(currentQuestion.section)}
                </span>
                {currentQuestion.question_type === 'CODING' && (
                  <span className="bg-purple-100 text-purple-700 text-xs font-semibold px-3 py-1 rounded-full">
                    Coding
                  </span>
                )}
                {currentQuestion.problem_title && (
                  <span className="text-sm font-semibold text-blue-900 dark:text-blue-200">{currentQuestion.problem_title}</span>
                )}
              </div>
              <p className="text-blue-900 dark:text-blue-200 font-medium leading-relaxed text-base">
                {currentQuestion.text}
              </p>
              {clarification && showClarification && (
                <div className="mt-3 p-3 bg-blue-50 border border-blue-200 rounded-xl text-sm text-blue-800">
                  <span className="font-semibold">Clarification: </span>{clarification}
                </div>
              )}
            </div>
          ) : (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-10 text-center">
              <Loader className="w-6 h-6 text-blue-400 animate-spin mx-auto mb-3" aria-hidden="true" />
              <p className="text-gray-400 text-sm">Waiting for your first question…</p>
            </div>
          )}

          {/* Active follow-up — shown prominently above response area */}
          {latestFollowUp && (
            <div className="bg-blue-600 rounded-2xl p-5 text-white shadow-md">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mb-2">Follow-up</p>
              <p className="font-semibold leading-relaxed">{latestFollowUp.text}</p>
            </div>
          )}

          {/* Response area */}
          {currentQuestion && (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 space-y-4">
              {isCoding ? (
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <label
                      htmlFor="code-response"
                      className="text-xs font-semibold tracking-widest uppercase text-blue-600"
                    >
                      Code — {currentQuestion.language ?? 'any language'}
                    </label>
                    <span className="text-xs text-gray-400 tabular-nums">{codeResponse.length} chars</span>
                  </div>
                  <textarea
                    id="code-response"
                    value={codeResponse}
                    onChange={(e) => setCodeResponse(e.target.value)}
                    rows={14}
                    className="w-full font-mono text-sm border border-blue-200 rounded-xl px-4 py-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-y bg-gray-950 text-green-400 placeholder-gray-600"
                    placeholder="// Write your code here…"
                    spellCheck={false}
                    aria-label="Code response"
                  />
                </div>
              ) : (
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <label
                      htmlFor="text-response"
                      className="text-xs font-semibold tracking-widest uppercase text-blue-600"
                    >
                      Your response
                    </label>
                    <span className="text-xs text-gray-400 tabular-nums">
                      {wordCount(response)} word{wordCount(response) !== 1 ? 's' : ''}
                    </span>
                  </div>
                  <textarea
                    id="text-response"
                    value={response}
                    onChange={(e) => { stopSpeaking(); setResponse(e.target.value) }}
                    rows={6}
                    className="w-full text-sm border border-blue-200 rounded-xl px-4 py-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-y text-blue-900 dark:text-blue-200 bg-white placeholder:text-gray-400"
                    placeholder="Type your answer here…"
                    aria-label="Text response"
                  />
                </div>
              )}

              {/* Transcribing / LLM thinking indicators */}
              {(isTranscribing || isWaitingForLLM) && (
                <div className="flex items-center gap-2 px-4 py-2 bg-blue-50 border border-blue-100 rounded-xl text-sm text-blue-700" aria-live="polite">
                  <Loader className="w-4 h-4 animate-spin flex-shrink-0" aria-hidden="true" />
                  {isTranscribing ? 'Transcribing your answer…' : 'Thinking…'}
                </div>
              )}

              {/* Voice recording */}
              <div className="flex items-center gap-3">
                {isSpeaking && (
                  <span className="text-xs text-blue-500 flex items-center gap-1 animate-pulse" aria-live="polite">
                    <Volume2 className="w-3 h-3" aria-hidden="true" /> AI speaking — click mic to interrupt
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleToggleRecording}
                  className={`flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium transition-colors ${
                    isRecording ? 'bg-red-600 text-white hover:bg-red-700' : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                  }`}
                  aria-pressed={isRecording}
                  aria-label={isRecording ? 'Stop recording' : isSpeaking ? 'Interrupt AI and record' : 'Start voice recording'}
                >
                  {isRecording ? <MicOff className="w-4 h-4" aria-hidden="true" /> : <Mic className="w-4 h-4" aria-hidden="true" />}
                  {isRecording ? 'Stop recording' : 'Record answer'}
                </button>

                {/* CSS-animated waveform — no Math.random flicker */}
                {isRecording && (
                  <div className="flex items-end gap-0.5 h-5" aria-label="Recording in progress" aria-live="polite">
                    {[0, 1, 2, 3, 4].map((i) => (
                      <div
                        key={i}
                        className="w-1 bg-red-500 rounded-full"
                        style={{
                          height: '100%',
                          animation: `waveBar 0.6s ease-in-out infinite alternate`,
                          animationDelay: `${i * 0.1}s`,
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-blue-50 gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <Button
                    size="md"
                    className="rounded-full"
                    onClick={handleSubmitResponse}
                    disabled={wsStatus !== 'connected' || isWaitingForLLM || (isCoding ? !codeResponse.trim() : !response.trim())}
                  >
                    <Send className="w-4 h-4" aria-hidden="true" />
                    Submit {isCoding ? 'code' : 'response'}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className={`rounded-full ${clarification && showClarification ? 'text-blue-700 bg-blue-50' : 'text-blue-500'}`}
                    disabled={wsStatus !== 'connected' || clarificationPending}
                    onClick={() => {
                      if (!activeQuestionId) return
                      if (clarification) {
                        // Already have clarification — just toggle visibility
                        setShowClarification((v) => !v)
                      } else {
                        // First request — fetch from server
                        setClarificationPending(true)
                        const sent = interviewWsClient.send('CLARIFICATION_REQUEST', {
                          question_id: activeQuestionId,
                          text: response.trim(),
                        })
                        if (!sent) {
                          setClarificationPending(false)
                          setErrorMsg('Connection unavailable. Reconnect before requesting clarification.')
                        }
                      }
                    }}
                    title="Ask the interviewer to rephrase or clarify the question"
                  >
                    <HelpCircle className="w-4 h-4" aria-hidden="true" />
                    {clarificationPending
                      ? 'Asking…'
                      : clarification
                      ? showClarification ? 'Hide clarification' : 'Show clarification'
                      : 'Need clarification?'}
                  </Button>
                </div>
                <span className="text-xs text-gray-400 hidden sm:inline">
                  or press <kbd className="px-1.5 py-0.5 text-xs bg-slate-100 rounded border border-slate-200 font-mono">⌘ Enter</kbd>
                </span>
              </div>
            </div>
          )}

          {/* Conversation thread — collapsed history */}
          {thread.length > 0 && (
            <details className="bg-white rounded-2xl shadow-sm border border-blue-100 overflow-hidden">
              <summary className="px-5 py-3 text-xs font-semibold tracking-widest uppercase text-blue-500 cursor-pointer hover:bg-blue-50 dark:hover:bg-blue-900/30 select-none">
                Conversation history ({thread.length} exchange{thread.length !== 1 ? 's' : ''})
              </summary>
              <div className="px-5 pb-5 max-h-64 overflow-y-auto space-y-3 mt-2">
                {thread.map((pair, i) => (
                  <div key={i}>
                    <p className="text-sm font-medium text-blue-900 dark:text-blue-200 mb-1">Q: {pair.question}</p>
                    <p className="text-sm text-gray-600 pl-3 border-l-2 border-blue-200">A: {pair.answer}</p>
                  </div>
                ))}
                <div ref={threadEndRef} />
              </div>
            </details>
          )}
        </main>
      </div>

      {/* Keyframe for waveform bars */}
      <style>{`
        @keyframes waveBar {
          from { transform: scaleY(0.3); }
          to   { transform: scaleY(1); }
        }
      `}</style>
    </div>
  )
}
