import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, FileText, Upload } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { useJobRoles } from '../../hooks/useJobRoles'
import { useWallet } from '../../hooks/useCredits'
import { useCreateInterview } from '../../hooks/useInterviews'
import { useStudentProfile, useUploadResume } from '../../hooks/useProfile'
import { useQueryClient } from '@tanstack/react-query'
import api from '../../lib/api'
import { Skeleton, SkeletonHero } from '../../components/ui/Skeleton'

function NewInterviewSkeleton() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <SkeletonHero />
      <div className="max-w-lg mx-auto animate-pulse">
        {/* Step indicator */}
        <div className="flex items-center justify-center gap-2 mb-6">
          {[1, 2].map((i) => (
            <div key={i} className="flex items-center gap-2">
              <Skeleton className="w-7 h-7 rounded-full" />
              <Skeleton className="h-3 w-16" />
              {i < 2 && <Skeleton className="h-0.5 w-8" />}
            </div>
          ))}
        </div>
        {/* Card */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-8">
          <Skeleton className="h-6 w-40 mb-6" />
          <Skeleton className="h-10 w-full rounded-lg mb-6" />
          <Skeleton className="h-10 w-full rounded-lg" />
        </div>
      </div>
    </PageContainer>
  )
}

const CREDIT_COST = 1

// Steps: 1 = select role, 2 = resume (only when no resume), 3 = confirm
type Step = 1 | 2 | 3

export default function NewInterviewPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: jobRoles = [], isLoading: rolesLoading } = useJobRoles()
  const { data: wallet } = useWallet()
  const { data: studentProfile } = useStudentProfile()
  const { mutate: createInterview, isPending: starting, error: startError } = useCreateInterview()
  const { mutate: uploadResume, isPending: uploadingResume } = useUploadResume()

  const hasResume = !!studentProfile?.resume_file_asset_id
  const totalSteps: 2 | 3 = hasResume ? 2 : 3

  const [step, setStep] = useState<Step>(1)
  const [selectedRoleId, setSelectedRoleId] = useState('')
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [resumeUploaded, setResumeUploaded] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const selectedRole = jobRoles.find((r) => r.id === selectedRoleId)
  const balance = wallet?.balance ?? 0
  const hasEnough = balance >= CREDIT_COST

  const confirmStep: Step = totalSteps === 2 ? 2 : 3

  const handleRoleContinue = () => {
    if (hasResume) {
      setStep(confirmStep)
    } else {
      setStep(2)
    }
  }

  const handleResumeFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    uploadResume(file, {
      onSuccess: () => {
        qc.invalidateQueries({ queryKey: ['student-profile'] })
        setResumeUploaded(true)
      },
    })
  }

  const handleConfirm = async () => {
    if (isSubmitting || starting) return
    setSubmitError(null)
    setIsSubmitting(true)
    try {
      const targetRes = await api.post<{ id: string }>('/job-targets', {
        job_role_id: selectedRoleId,
        is_primary: true,
      })
      const student_job_target_id = targetRes.data.id
      createInterview(
        { student_job_target_id, configuration_scope: 'INSTITUTION' },
        {
          onSuccess: (response) => {
            navigate(`/student/interviews/${response.attempt_id}/waiting`)
          },
          onError: (err) => {
            setSubmitError(err.message)
            setIsSubmitting(false)
          },
        }
      )
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to create job target'
      setSubmitError(msg)
      setIsSubmitting(false)
    }
  }

  const stepLabels =
    totalSteps === 2
      ? ['Select role', 'Confirm']
      : ['Select role', 'Resume', 'Confirm']

  const displayStep = step > confirmStep ? confirmStep : step

  if (rolesLoading) return <NewInterviewSkeleton />

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="New Interview"
        subtitle="Choose your target role and start an AI-powered interview session"
      />

      {/* Step indicator */}
      <div className="flex items-center gap-4 mb-8">
        {stepLabels.map((label, idx) => {
          const s = idx + 1
          return (
            <div key={s} className="flex items-center gap-2">
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold transition-colors ${
                  displayStep === s
                    ? 'bg-blue-600 text-white'
                    : displayStep > s
                    ? 'bg-green-500 text-white'
                    : 'bg-blue-100 text-blue-400'
                }`}
                aria-current={displayStep === s ? 'step' : undefined}
              >
                {s}
              </div>
              <span
                className={`text-sm font-medium ${
                  displayStep === s ? 'text-blue-900 dark:text-blue-200' : 'text-gray-400'
                }`}
              >
                {label}
              </span>
              {s < stepLabels.length && <div className="w-8 h-px bg-blue-100 mx-2" />}
            </div>
          )
        })}
      </div>

      <div
        className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-8 max-w-lg"
        style={{ animationDelay: '0.1s' }}
      >
        {/* ── Step 1: Select role ── */}
        {step === 1 && (
          <>
            <h2 className="text-xl font-bold text-blue-900 dark:text-blue-200 mb-2">
              Select a job role
            </h2>
            <p className="text-sm text-gray-500 mb-6">
              Choose the role you want to be interviewed for. This determines the interview
              content and evaluation criteria.
            </p>
            {!rolesLoading && (
              <div className="space-y-4">
                <Select
                  label="Job role"
                  value={selectedRoleId}
                  onChange={(value) => setSelectedRoleId(value)}
                  options={[
                    { value: '', label: 'Select a role…' },
                    ...jobRoles.map((r) => ({ value: r.id, label: r.name })),
                  ]}
                />
                {selectedRole?.description && (
                  <p className="text-sm text-gray-600 bg-blue-50 rounded-xl p-3">
                    {selectedRole.description}
                  </p>
                )}
                <Button
                  size="md"
                  className="w-full rounded-full"
                  onClick={handleRoleContinue}
                  disabled={!selectedRoleId}
                >
                  Continue →
                </Button>
              </div>
            )}
          </>
        )}

        {/* ── Step 2: Resume (only shown when no resume exists) ── */}
        {step === 2 && totalSteps === 3 && (
          <>
            <h2 className="text-xl font-bold text-blue-900 dark:text-blue-200 mb-2">
              Upload your resume
            </h2>
            <p className="text-sm text-gray-500 mb-6">
              A resume helps the AI tailor questions to your background. You can skip this
              and still start the interview with just the job role.
            </p>

            {resumeUploaded ? (
              <div className="flex items-center gap-3 p-4 bg-green-50 border border-green-200 rounded-xl mb-6">
                <FileText className="w-5 h-5 text-green-600 flex-shrink-0" aria-hidden="true" />
                <p className="text-sm font-medium text-green-800">Resume uploaded successfully</p>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={uploadingResume}
                className="w-full border-2 border-dashed border-blue-200 rounded-xl p-8 flex flex-col items-center gap-3 hover:border-blue-400 hover:bg-blue-50 transition-colors mb-6 disabled:opacity-50"
              >
                {uploadingResume ? (
                  <span className="text-sm text-blue-600 font-medium">Uploading…</span>
                ) : (
                  <>
                    <Upload className="w-8 h-8 text-blue-400" aria-hidden="true" />
                    <span className="text-sm font-semibold text-blue-700">
                      Click to upload resume
                    </span>
                    <span className="text-xs text-gray-400">PDF, DOC, DOCX</span>
                  </>
                )}
              </button>
            )}

            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.doc,.docx"
              className="hidden"
              onChange={handleResumeFile}
            />

            <div className="flex gap-3">
              <Button
                variant="secondary"
                size="md"
                className="rounded-full"
                onClick={() => setStep(1)}
                disabled={uploadingResume}
              >
                Back
              </Button>
              <Button
                size="md"
                className="flex-1 rounded-full"
                onClick={() => setStep(confirmStep)}
                disabled={uploadingResume}
              >
                {resumeUploaded ? 'Continue →' : 'Skip, continue without resume →'}
              </Button>
            </div>
          </>
        )}

        {/* ── Confirm step ── */}
        {step === confirmStep && (
          <>
            <h2 className="text-xl font-bold text-blue-900 dark:text-blue-200 mb-2">
              Confirm interview
            </h2>
            <p className="text-sm text-gray-500 mb-6">
              Review the details before starting your interview session.
            </p>

            <div className="space-y-4 mb-6">
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">
                  Job role
                </span>
                <span className="text-sm text-blue-700 font-semibold">
                  {selectedRole?.name ?? '—'}
                </span>
              </div>
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">
                  Resume
                </span>
                <span
                  className={`text-sm font-semibold ${
                    hasResume || resumeUploaded ? 'text-green-700' : 'text-gray-400'
                  }`}
                >
                  {hasResume || resumeUploaded ? 'Uploaded' : 'Not provided'}
                </span>
              </div>
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">
                  Credit cost
                </span>
                <span className="text-sm text-blue-700 font-semibold">{CREDIT_COST} credit</span>
              </div>
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">
                  Your balance
                </span>
                <span
                  className={`text-sm font-semibold ${
                    hasEnough ? 'text-green-700' : 'text-red-700'
                  }`}
                >
                  {balance} credits
                </span>
              </div>
            </div>

            {!hasEnough && (
              <div className="flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-xl mb-4">
                <AlertTriangle
                  className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <div>
                  <p className="text-sm font-semibold text-red-800">Insufficient credits</p>
                  <p className="text-sm text-red-700">
                    You need at least {CREDIT_COST} credit to start a self-service interview.
                  </p>
                </div>
              </div>
            )}

            {balance > 0 && balance <= 2 && hasEnough && (
              <div className="flex items-start gap-3 p-4 bg-yellow-50 border border-yellow-200 rounded-xl mb-4">
                <AlertTriangle
                  className="w-5 h-5 text-yellow-500 flex-shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <p className="text-sm text-yellow-800">
                  Low balance — you have only {balance} credit{balance !== 1 ? 's' : ''} remaining
                  after this interview.
                </p>
              </div>
            )}

            {(startError instanceof Error || submitError) && (
              <p className="text-sm text-red-600 mb-4" role="alert">
                {submitError ?? (startError instanceof Error ? startError.message : '')}
              </p>
            )}

            <div className="flex gap-3">
              <Button
                variant="secondary"
                size="md"
                className="rounded-full"
                onClick={() => setStep(totalSteps === 2 ? 1 : 2)}
                disabled={isSubmitting || starting}
              >
                Back
              </Button>
              <Button
                size="md"
                className="flex-1 rounded-full"
                onClick={handleConfirm}
                loading={isSubmitting || starting}
                disabled={!hasEnough || isSubmitting || starting}
              >
                Start interview
              </Button>
            </div>
          </>
        )}
      </div>
    </PageContainer>
  )
}
