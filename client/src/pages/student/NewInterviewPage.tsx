import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { Spinner } from '../../components/ui/Spinner'
import { useJobRoles } from '../../hooks/useJobRoles'
import { useWallet } from '../../hooks/useCredits'
import { useCreateInterview } from '../../hooks/useInterviews'
import api from '../../lib/api'

const CREDIT_COST = 1

export default function NewInterviewPage() {
  const navigate = useNavigate()
  const { data: jobRoles = [], isLoading: rolesLoading } = useJobRoles()
  const { data: wallet } = useWallet()
  const { mutate: createInterview, isPending: starting, error: startError } = useCreateInterview()

  const [step, setStep] = useState<1 | 2>(1)
  const [selectedRoleId, setSelectedRoleId] = useState('')
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const selectedRole = jobRoles.find((r) => r.id === selectedRoleId)
  const balance = wallet?.balance ?? 0
  const hasEnough = balance >= CREDIT_COST

  const handleConfirm = async () => {
    if (isSubmitting || starting) return
    setSubmitError(null)
    setIsSubmitting(true)
    try {
      // Create or reuse a job target for the selected role, then start the interview.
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

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="New Interview"
        subtitle="Choose your target role and start an AI-powered interview session"
      />

      {/* Step indicator */}
      <div className="flex items-center gap-4 mb-8">
        {[1, 2].map((s) => (
          <div key={s} className="flex items-center gap-2">
            <div
              className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold transition-colors ${
                step === s
                  ? 'bg-blue-600 text-white'
                  : step > s
                  ? 'bg-green-500 text-white'
                  : 'bg-blue-100 text-blue-400'
              }`}
              aria-current={step === s ? 'step' : undefined}
            >
              {s}
            </div>
            <span
              className={`text-sm font-medium ${
                step === s ? 'text-blue-900 dark:text-blue-200' : 'text-gray-400'
              }`}
            >
              {s === 1 ? 'Select role' : 'Confirm'}
            </span>
            {s < 2 && <div className="w-8 h-px bg-blue-100 mx-2" />}
          </div>
        ))}
      </div>

      <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-8 max-w-lg" style={{ animationDelay: '0.1s' }}>
        {step === 1 && (
          <>
            <h2 className="text-xl font-bold text-blue-900 dark:text-blue-200 mb-2">Select a job role</h2>
            <p className="text-sm text-gray-500 mb-6">
              Choose the role you want to be interviewed for. This determines the interview
              content and evaluation criteria.
            </p>
            {rolesLoading ? (
              <div className="flex justify-center py-6">
                <Spinner />
              </div>
            ) : (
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
                  onClick={() => setStep(2)}
                  disabled={!selectedRoleId}
                >
                  Continue →
                </Button>
              </div>
            )}
          </>
        )}

        {step === 2 && (
          <>
            <h2 className="text-xl font-bold text-blue-900 dark:text-blue-200 mb-2">Confirm interview</h2>
            <p className="text-sm text-gray-500 mb-6">
              Review the details before starting your interview session.
            </p>

            <div className="space-y-4 mb-6">
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">Job role</span>
                <span className="text-sm text-blue-700 font-semibold">
                  {selectedRole?.name ?? '—'}
                </span>
              </div>
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">Credit cost</span>
                <span className="text-sm text-blue-700 font-semibold">
                  {CREDIT_COST} credit
                </span>
              </div>
              <div className="flex items-center justify-between p-4 bg-blue-50 rounded-xl">
                <span className="text-sm font-medium text-blue-900 dark:text-blue-200">Your balance</span>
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
                onClick={() => setStep(1)}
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
