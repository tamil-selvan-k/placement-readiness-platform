import { useEffect, useRef, useState, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { CheckCircle, Mic, MicOff, Send, Wifi, WifiOff, Loader } from 'lucide-react'
import { interviewWsClient } from '../../lib/wsClient'
import { useAuthStore } from '../../stores/authStore'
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
  question_text: string
  section: Section
  question_type: 'TEXT' | 'CODING'
  language?: string
  problem_title?: string
}

interface TimerData {
  overall_remaining: number
  section_remaining: number
}

interface FollowUpData {
  question_text: string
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
      <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full bg-yellow-100 text-yellow-700">
        <Loader className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
        Reconnecting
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

export default function InterviewPage() {
  const { id: attemptId = '' } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const accessToken = useAuthStore((s) => s.accessToken)
  const wsStatus = useWsStore((s) => s.status)

  const [currentQuestion, setCurrentQuestion] = useState<QuestionDeliverData | null>(null)
  const [currentSection, setCurrentSection] = useState<Section>('INTRODUCTION')
  const [followUps, setFollowUps] = useState<FollowUpData[]>([])
  const [thread, setThread] = useState<QaPair[]>([])
  const [overallRemaining, setOverallRemaining] = useState<number>(0)
  const [sectionRemaining, setSectionRemaining] = useState<number>(0)
  const [response, setResponse] = useState('')
  const [codeResponse, setCodeResponse] = useState('')
  const [isRecording, setIsRecording] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [isComplete, setIsComplete] = useState(false)
  const [reconnectedMsg, setReconnectedMsg] = useState(false)

  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const threadEndRef = useRef<HTMLDivElement>(null)

  const isLowTime = overallRemaining > 0 && overallRemaining < 60
  const isCoding = currentQuestion?.question_type === 'CODING'

  // Connect on mount, disconnect on unmount
  useEffect(() => {
    if (!attemptId) return
    interviewWsClient.connect(attemptId, accessToken ?? undefined)
    return () => {
      interviewWsClient.disconnect()
    }
  }, [attemptId, accessToken])

  // Register WS message handlers
  useEffect(() => {
    const offQuestion = interviewWsClient.on('QUESTION_DELIVER', (data) => {
      const q = data as QuestionDeliverData
      setCurrentQuestion(q)
      setFollowUps([])
      setResponse('')
      setCodeResponse('')
      setThread([])
      interviewWsClient.send('QUESTION_DELIVERED_ACK', { question_id: q.question_id })
    })

    const offSection = interviewWsClient.on('SECTION_TRANSITION', (data) => {
      const d = data as { section: Section }
      setCurrentSection(d.section)
    })

    const offFollowUp = interviewWsClient.on('FOLLOW_UP', (data) => {
      const d = data as FollowUpData
      setFollowUps((prev) => [...prev, d])
    })

    const offComplete = interviewWsClient.on('INTERVIEW_COMPLETE', () => {
      setIsComplete(true)
    })

    const offTimer = interviewWsClient.on('TIMER_UPDATE', (data) => {
      const d = data as TimerData
      setOverallRemaining(d.overall_remaining)
      setSectionRemaining(d.section_remaining)
    })

    const offError = interviewWsClient.on('ERROR', (data) => {
      const d = data as { message: string }
      setErrorMsg(d.message)
    })

    const offReconnected = interviewWsClient.on('RECONNECTED', () => {
      setReconnectedMsg(true)
      setTimeout(() => setReconnectedMsg(false), 3000)
    })

    return () => {
      offQuestion()
      offSection()
      offFollowUp()
      offComplete()
      offTimer()
      offError()
      offReconnected()
    }
  }, [])

  // Proctoring event listeners
  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') {
        interviewWsClient.send('PROCTORING_EVENT', { subtype: 'TAB_SWITCH' })
      }
    }
    const onBlur = () => interviewWsClient.send('PROCTORING_EVENT', { subtype: 'WINDOW_BLUR' })
    const onFullscreen = () => {
      if (!document.fullscreenElement) {
        interviewWsClient.send('PROCTORING_EVENT', { subtype: 'FULLSCREEN_EXIT' })
      }
    }
    const onCopyPaste = () => interviewWsClient.send('PROCTORING_EVENT', { subtype: 'COPY_PASTE' })

    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('blur', onBlur)
    document.addEventListener('fullscreenchange', onFullscreen)
    document.addEventListener('copy', onCopyPaste)
    document.addEventListener('paste', onCopyPaste)

    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('fullscreenchange', onFullscreen)
      document.removeEventListener('copy', onCopyPaste)
      document.removeEventListener('paste', onCopyPaste)
    }
  }, [])

  // Auto-scroll thread
  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [thread, followUps])

  const handleSubmitResponse = useCallback(() => {
    if (!currentQuestion) return
    const answer = isCoding ? codeResponse : response
    if (!answer.trim()) return

    if (isCoding) {
      interviewWsClient.send('CODE_SUBMIT', {
        question_id: currentQuestion.question_id,
        code: codeResponse,
        language: currentQuestion.language,
      })
    } else {
      interviewWsClient.send('RESPONSE_SUBMIT', {
        question_id: currentQuestion.question_id,
        response: answer,
      })
    }

    setThread((prev) => [
      ...prev,
      { question: currentQuestion.question_text, answer },
    ])
    setResponse('')
    setCodeResponse('')
  }, [currentQuestion, isCoding, response, codeResponse])

  const handleCompleteInterview = () => {
    interviewWsClient.send('INTERVIEW_COMPLETE_REQUEST', {})
  }

  const handleToggleRecording = async () => {
    if (isRecording) {
      mediaRecorderRef.current?.stop()
      setIsRecording(false)
      interviewWsClient.send('VOICE_END', { text: 'END' })
      return
    }

    if (!navigator.mediaDevices) return

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' })
      mediaRecorderRef.current = mr
      mr.ondataavailable = (evt) => {
        if (evt.data.size > 0) {
          evt.data.arrayBuffer().then((buf) => {
            interviewWsClient['ws' as never] &&
              (interviewWsClient as unknown as { ws: WebSocket }).ws?.send(buf)
          })
        }
      }
      mr.start(250)
      setIsRecording(true)
    } catch {
      setErrorMsg('Microphone access denied. Please allow microphone permissions.')
    }
  }

  // Completion screen
  if (isComplete) {
    return (
      <div className="min-h-screen bg-blue-50 flex items-center justify-center">
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-12 text-center max-w-md">
          <div className="flex justify-center mb-4">
            <CheckCircle className="w-16 h-16 text-green-500" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-bold text-blue-900 mb-2">Interview Complete</h1>
          <p className="text-gray-500 mb-8">
            Your interview has been submitted. Your report will be ready shortly.
          </p>
          <Button
            size="lg"
            className="rounded-full w-full"
            onClick={() => navigate(`/student/reports/${attemptId}`)}
          >
            View Report
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-blue-50">
      {/* Top bar */}
      <div className="bg-white border-b border-blue-100 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <span className="text-sm font-semibold text-blue-900">Interview Session</span>
          <ConnectionBadge status={wsStatus} />
        </div>
        <div className="flex items-center gap-4">
          {reconnectedMsg && (
            <span className="text-xs text-green-600 font-medium">Reconnected</span>
          )}
          <Button
            variant="danger"
            size="sm"
            className="rounded-full"
            onClick={handleCompleteInterview}
          >
            End Interview
          </Button>
        </div>
      </div>

      {errorMsg && (
        <div
          className="mx-6 mt-3 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700 flex items-center justify-between"
          role="alert"
        >
          {errorMsg}
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="ml-4 text-red-400 hover:text-red-600"
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      <div className="flex flex-col lg:flex-row gap-6 p-6">
        {/* Left column — navigation & timers */}
        <aside className="w-full lg:w-64 flex-shrink-0 space-y-5">
          {/* Section stepper */}
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-5">
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-4">
              Progress
            </p>
            <ol className="space-y-2">
              {SECTIONS.map((sec, i) => {
                const idx = SECTIONS.indexOf(currentSection)
                const done = i < idx
                const active = sec === currentSection
                return (
                  <li key={sec} className="flex items-center gap-3">
                    <div
                      className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 ${
                        done
                          ? 'bg-green-500 text-white'
                          : active
                          ? 'bg-blue-600 text-white'
                          : 'bg-blue-100 text-blue-400'
                      }`}
                      aria-current={active ? 'step' : undefined}
                    >
                      {done ? '✓' : i + 1}
                    </div>
                    <span
                      className={`text-xs font-medium ${
                        active ? 'text-blue-900' : done ? 'text-green-700' : 'text-gray-400'
                      }`}
                    >
                      {sec.replace('_', ' ')}
                    </span>
                  </li>
                )
              })}
            </ol>
          </div>

          {/* Timers */}
          <div className="bg-blue-800 rounded-2xl shadow-sm p-5 text-white">
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mb-3">
              Overall time
            </p>
            <p
              className={`text-3xl font-bold font-mono ${isLowTime ? 'text-red-300' : 'text-white'}`}
              data-testid="overall-timer"
              aria-live="polite"
              aria-label={`Overall time remaining: ${formatSeconds(overallRemaining)}`}
            >
              {formatSeconds(overallRemaining)}
            </p>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mt-4 mb-2">
              Section time
            </p>
            <p
              className="text-xl font-bold font-mono text-blue-100"
              data-testid="section-timer"
              aria-live="polite"
              aria-label={`Section time remaining: ${formatSeconds(sectionRemaining)}`}
            >
              {formatSeconds(sectionRemaining)}
            </p>
          </div>
        </aside>

        {/* Right column — question & response */}
        <main className="flex-1 space-y-5">
          {/* Current question */}
          {currentQuestion ? (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
              <div className="flex items-center gap-3 mb-3">
                <span className="bg-blue-100 text-blue-700 text-xs font-semibold px-3 py-1 rounded-full">
                  {currentQuestion.section.replace('_', ' ')}
                </span>
                {isCoding && currentQuestion.problem_title && (
                  <span className="text-sm font-semibold text-blue-900">
                    {currentQuestion.problem_title}
                  </span>
                )}
              </div>
              <p className="text-blue-900 font-medium leading-relaxed">
                {currentQuestion.question_text}
              </p>
            </div>
          ) : (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-8 text-center">
              <Loader className="w-6 h-6 text-blue-400 animate-spin mx-auto mb-2" aria-hidden="true" />
              <p className="text-gray-400 text-sm">Waiting for question…</p>
            </div>
          )}

          {/* Follow-up thread */}
          {(thread.length > 0 || followUps.length > 0) && (
            <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-5 max-h-64 overflow-y-auto">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-3">
                Conversation thread
              </p>
              {thread.map((pair, i) => (
                <div key={i} className="mb-3">
                  <p className="text-sm font-medium text-blue-900 mb-1">Q: {pair.question}</p>
                  <p className="text-sm text-gray-600 pl-3 border-l-2 border-blue-200">
                    A: {pair.answer}
                  </p>
                </div>
              ))}
              {followUps.map((fu, i) => (
                <div key={`fu-${i}`} className="mt-2 p-3 bg-blue-50 rounded-xl">
                  <p className="text-sm font-medium text-blue-900">Follow-up: {fu.question_text}</p>
                </div>
              ))}
              <div ref={threadEndRef} />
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
                    <span className="text-xs text-gray-400">
                      {codeResponse.length} chars
                    </span>
                  </div>
                  <textarea
                    id="code-response"
                    value={codeResponse}
                    onChange={(e) => setCodeResponse(e.target.value)}
                    rows={12}
                    className="w-full font-mono text-sm border border-blue-200 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500 resize-y bg-gray-950 text-green-400 placeholder-gray-600"
                    placeholder="// Write your code here…"
                    spellCheck={false}
                    aria-label="Code response"
                  />
                </div>
              ) : (
                <div>
                  <label
                    htmlFor="text-response"
                    className="block text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2"
                  >
                    Your response
                  </label>
                  <textarea
                    id="text-response"
                    value={response}
                    onChange={(e) => setResponse(e.target.value)}
                    rows={5}
                    className="w-full text-sm border border-blue-200 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500 resize-y text-blue-900"
                    placeholder="Type your answer here…"
                    aria-label="Text response"
                  />
                </div>
              )}

              {/* Voice recording */}
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleToggleRecording}
                  className={`flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium transition-colors ${
                    isRecording
                      ? 'bg-red-600 text-white hover:bg-red-700'
                      : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                  }`}
                  aria-pressed={isRecording}
                  aria-label={isRecording ? 'Stop recording' : 'Start voice recording'}
                >
                  {isRecording ? (
                    <MicOff className="w-4 h-4" aria-hidden="true" />
                  ) : (
                    <Mic className="w-4 h-4" aria-hidden="true" />
                  )}
                  {isRecording ? 'Stop recording' : 'Record answer'}
                </button>

                {/* Animated waveform */}
                {isRecording && (
                  <div
                    className="flex items-end gap-0.5 h-6"
                    aria-label="Recording in progress"
                    aria-live="polite"
                  >
                    {[1, 2, 3, 4, 5].map((bar) => (
                      <div
                        key={bar}
                        className="w-1 bg-red-500 rounded-full"
                        style={{
                          height: `${Math.random() * 60 + 40}%`,
                          animation: `pulse ${0.4 + bar * 0.1}s ease-in-out infinite alternate`,
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>

              <div className="flex items-center gap-3 pt-2 border-t border-blue-50">
                <Button
                  size="md"
                  className="rounded-full"
                  onClick={handleSubmitResponse}
                  disabled={isCoding ? !codeResponse.trim() : !response.trim()}
                >
                  <Send className="w-4 h-4" aria-hidden="true" />
                  Submit {isCoding ? 'code' : 'response'}
                </Button>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
