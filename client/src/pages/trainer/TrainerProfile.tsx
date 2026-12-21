import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { useProfile, useUpdateProfile } from '../../hooks/useProfile'
import { Skeleton } from '../../components/ui/Skeleton'

function TrainerProfileSkeleton() {
  return (
    <PageContainer className="max-w-lg">
      <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-gray-100 dark:border-gray-700 p-8 space-y-5">
        <Skeleton className="h-6 w-36 mb-2" />
        <Skeleton className="h-10 w-full rounded-lg" />
        <Skeleton className="h-10 w-full rounded-lg" />
        <Skeleton className="h-10 w-full rounded-lg" />
        <div className="flex gap-3 pt-2">
          <Skeleton className="h-9 w-24 rounded-lg" />
          <Skeleton className="h-9 w-24 rounded-lg" />
        </div>
      </div>
    </PageContainer>
  )
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })
}

function statusChip(status?: string): string {
  if (status === 'ACTIVE') return 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-400'
  if (status === 'SUSPENDED') return 'bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-400'
  return 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300'
}

export default function TrainerProfile() {
  const navigate = useNavigate()
  const { data: profile, isLoading: profileLoading } = useProfile()
  const { mutate: updateProfile, isPending: saving } = useUpdateProfile()

  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (profile) {
      setDisplayName(profile.display_name ?? '')
      setPhone(profile.phone_number ?? '')
    }
  }, [profile])

  function handleSave() {
    updateProfile(
      { display_name: displayName.trim(), phone_number: phone.trim() || null },
      {
        onSuccess: () => {
          setSaved(true)
          setTimeout(() => setSaved(false), 2500)
        },
      }
    )
  }

  if (profileLoading) return <TrainerProfileSkeleton />

  return (
    <PageContainer>
      <button
        onClick={() => navigate(-1)}
        className="flex items-center gap-1.5 text-sm text-slate-500 dark:text-gray-400 hover:text-slate-800 dark:hover:text-gray-100 mb-5 transition-colors cursor-pointer"
      >
        <ArrowLeft className="w-4 h-4" />
        Back
      </button>

      <div className="mb-6">
        <p className="text-xs font-semibold uppercase tracking-widest text-blue-600 dark:text-blue-400 mb-1">
          Trainer
        </p>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{profile?.display_name}</h1>
        <p className="text-sm text-slate-500 dark:text-gray-400 mt-0.5">{profile?.email}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        {/* ── Left: form sections ── */}
        <div className="lg:col-span-2 space-y-6">
          {/* Basic Info */}
          <div className="bg-white dark:bg-gray-800 rounded-2xl border border-slate-100 dark:border-gray-700 p-6">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-400 dark:text-gray-500 mb-5">
              Basic Info
            </h2>
            <div className="space-y-4">
              <Input
                label="Display Name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Your full name"
              />
              <Input
                label="Phone Number"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 00000 00000"
              />
            </div>
          </div>

          {/* Account Details */}
          <div className="bg-white dark:bg-gray-800 rounded-2xl border border-slate-100 dark:border-gray-700 p-6">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-400 dark:text-gray-500 mb-5">
              Account Details
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-gray-500 mb-1">Email</p>
                <p className="text-sm text-slate-700 dark:text-gray-200">{profile?.email}</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-gray-500 mb-1">Role</p>
                <p className="text-sm text-slate-700 dark:text-gray-200">Trainer</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-gray-500 mb-1">Status</p>
                <span className={`inline-flex items-center text-xs font-semibold px-2.5 py-1 rounded-full ${statusChip(profile?.account_status)}`}>
                  {profile?.account_status ?? '—'}
                </span>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-gray-500 mb-1">Member Since</p>
                <p className="text-sm text-slate-700 dark:text-gray-200">
                  {profile?.created_at ? formatDate(profile.created_at) : '—'}
                </p>
              </div>
              {profile?.institution_id && (
                <div className="sm:col-span-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-gray-500 mb-1">Institution ID</p>
                  <p className="text-sm font-mono text-slate-500 dark:text-gray-400">{profile.institution_id}</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* ── Right: actions sidebar ── */}
        <div className="space-y-4">
          <div className="bg-white dark:bg-gray-800 rounded-2xl border border-slate-100 dark:border-gray-700 p-5">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-400 dark:text-gray-500 mb-4">
              Actions
            </h2>
            <Button
              className="w-full"
              onClick={handleSave}
              disabled={saving || !displayName.trim()}
            >
              {saving ? 'Saving…' : saved ? 'Saved!' : 'Save Changes'}
            </Button>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-2xl border border-slate-100 dark:border-gray-700 p-5">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-400 dark:text-gray-500 mb-3">
              Account
            </h2>
            <div>
              <p className="text-xs text-slate-400 dark:text-gray-500 mb-1">Status</p>
              <span className={`inline-flex items-center text-xs font-semibold px-2.5 py-1 rounded-full ${statusChip(profile?.account_status)}`}>
                {profile?.account_status ?? '—'}
              </span>
            </div>
          </div>
        </div>
      </div>
    </PageContainer>
  )
}
