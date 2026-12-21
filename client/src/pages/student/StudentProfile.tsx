import { useState, useRef, useEffect } from 'react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Skeleton, SkeletonHero, SkeletonText } from '../../components/ui/Skeleton'

function StudentProfileSkeleton() {
  return (
    <PageContainer className="bg-blue-50 dark:bg-gray-950 min-h-screen">
      <SkeletonHero />
      <div className="max-w-2xl mx-auto space-y-6">
        {/* Profile card */}
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-32 mb-5" />
          <div className="space-y-4">
            <Skeleton className="h-10 w-full rounded-lg" />
            <Skeleton className="h-10 w-full rounded-lg" />
            <Skeleton className="h-9 w-28 rounded-lg mt-2" />
          </div>
        </div>
        {/* Resume card */}
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-28 mb-4" />
          <Skeleton className="h-14 w-full rounded-xl mb-3" />
          <Skeleton className="h-9 w-36 rounded-lg" />
        </div>
        {/* Job target card */}
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-28 mb-4" />
          <Skeleton className="h-10 w-full rounded-lg mb-3" />
          <Skeleton className="h-9 w-28 rounded-lg" />
        </div>
        {/* Memberships */}
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-36 mb-4" />
          {[1, 2].map((i) => (
            <div key={i} className="flex items-center gap-3 mb-3">
              <Skeleton className="w-9 h-9 rounded-lg flex-shrink-0" />
              <SkeletonText lines={2} className="flex-1" />
            </div>
          ))}
        </div>
      </div>
    </PageContainer>
  )
}
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Select } from '../../components/ui/Select'
import { useProfile, useUpdateProfile, useUploadResume, useStudentProfile } from '../../hooks/useProfile'
import { useFile } from '../../hooks/useFiles'
import { useJobTarget, useCreateJobTarget, useUploadJobDescription } from '../../hooks/useJobTarget'
import { useJobRoles } from '../../hooks/useJobRoles'
import { useGroupMemberships, useRedeemGroupKey } from '../../hooks/useGroupMemberships'

function extractionChip(status?: string): string {
  switch (status) {
    case 'EXTRACTING': return 'bg-blue-100 text-blue-700'
    case 'EXTRACTED': return 'bg-green-100 text-green-700'
    case 'FAILED': return 'bg-red-100 text-red-700'
    default: return 'bg-gray-100 text-gray-600'
  }
}

function membershipChip(status: string): string {
  if (status === 'ACTIVE') return 'bg-green-100 text-green-700'
  if (status === 'ENDED' || status === 'REVOKED') return 'bg-red-100 text-red-700'
  if (status === 'PENDING') return 'bg-yellow-100 text-yellow-700'
  return 'bg-gray-100 text-gray-600'
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

type AccordionKey = 'skills' | 'technologies' | 'projects' | 'experience' | null

export default function StudentProfile() {
  const { data: profile, isLoading: profileLoading } = useProfile()
  const { mutate: updateProfile, isPending: savingProfile } = useUpdateProfile()
  const { mutate: uploadResume, isPending: uploadingResume } = useUploadResume()
  const { data: studentProfile } = useStudentProfile()
  const { data: resumeFile } = useFile(studentProfile?.resume_file_asset_id ?? undefined)
  const { data: jobTarget, isLoading: targetLoading } = useJobTarget()
  const { mutate: createTarget, isPending: savingTarget } = useCreateJobTarget()
  const { mutate: uploadJd, isPending: uploadingJd } = useUploadJobDescription()
  const { data: jobRoles = [] } = useJobRoles()
  const { data: memberships = [], isLoading: membershipsLoading } = useGroupMemberships()
  const { mutate: redeemKey, isPending: redeemingKey, error: redeemError } = useRedeemGroupKey()

  const [displayName, setDisplayName] = useState('')
  const [openSection, setOpenSection] = useState<AccordionKey>(null)
  const [selectedRole, setSelectedRole] = useState('')
  const [groupKey, setGroupKey] = useState('')
  const [profileSaved, setProfileSaved] = useState(false)

  const fileInputRef = useRef<HTMLInputElement>(null)
  const jdInputRef = useRef<HTMLInputElement>(null)
  const redeemIdempotencyKeyRef = useRef<string>(crypto.randomUUID())
  // Track the last-submitted key value so we can detect when the user changes
  // keys and need a fresh idempotency UUID (prevents a false 409 when the
  // previous submission succeeded on the server but the client never got the
  // response and therefore never rotated the UUID).
  const lastSubmittedKeyRef = useRef<string>('')

  useEffect(() => {
    if (profile?.display_name) setDisplayName(profile.display_name)
  }, [profile?.display_name])

  useEffect(() => {
    if (jobTarget?.job_role_id) setSelectedRole(jobTarget.job_role_id)
  }, [jobTarget?.job_role_id])

  const handleSaveProfile = (e: React.FormEvent) => {
    e.preventDefault()
    updateProfile(
      { display_name: displayName },
      {
        onSuccess: () => {
          setProfileSaved(true)
          setTimeout(() => setProfileSaved(false), 2000)
        },
      }
    )
  }

  const handleResumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) uploadResume(file)
  }

  const handleJdChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) {
      uploadJd(file, {
        onSuccess: (res) => {
          if (selectedRole) createTarget({ job_role_id: selectedRole, jd_file_id: res.file_id })
        },
      })
    }
  }

  const handleSetTarget = (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedRole) return
    createTarget({ job_role_id: selectedRole })
  }

  const handleRedeemKey = (e: React.FormEvent) => {
    e.preventDefault()
    const keyValue = groupKey.trim()
    if (!keyValue) return
    // Rotate the idempotency UUID whenever the user submits a different key
    // value from last time.  This prevents a false 409 "idempotency key used
    // with a different group key" in the scenario where:
    //   1. User submits key A → server commits → network drops before onSuccess
    //   2. User enters key B → same UUID → server sees mismatch → 409
    if (keyValue !== lastSubmittedKeyRef.current) {
      redeemIdempotencyKeyRef.current = crypto.randomUUID()
      lastSubmittedKeyRef.current = keyValue
    }
    redeemKey(
      { key: keyValue, idempotency_key: redeemIdempotencyKeyRef.current },
      {
        onSuccess: () => {
          setGroupKey('')
          // Also rotate after success so the next key gets its own idempotency slot
          redeemIdempotencyKeyRef.current = crypto.randomUUID()
          lastSubmittedKeyRef.current = ''
        },
      }
    )
  }

  const toggleSection = (section: AccordionKey) =>
    setOpenSection((prev) => (prev === section ? null : section))

  if (profileLoading) return <StudentProfileSkeleton />

  return (
    <PageContainer className="bg-blue-50 dark:bg-gray-900 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="Profile"
        subtitle="Manage your personal details, resume, and group memberships"
      />

      {/* Personal details */}
      <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 p-6 mb-6" style={{ animationDelay: '0.1s' }}>
        <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Personal details</h2>
        <form onSubmit={handleSaveProfile} className="space-y-4 max-w-sm">
          <Input
            label="Display name"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            required
          />
          <Input label="Email" value={profile?.email ?? ''} disabled />
          <div className="flex items-center gap-3">
            <Button type="submit" loading={savingProfile} size="md" className="rounded-full">
              Save changes
            </Button>
            {profileSaved && (
              <span className="text-sm text-green-600 font-medium">Saved!</span>
            )}
          </div>
        </form>
      </div>

      {/* Resume upload */}
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 p-6 mb-6">
        <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Resume</h2>
        {/* Current resume file card */}
        {resumeFile && (
          <div className="flex items-center gap-3 p-3 mb-4 rounded-xl border border-blue-100 dark:border-gray-700 bg-blue-50 dark:bg-gray-700/40">
            <div className="flex-shrink-0 w-9 h-9 rounded-lg bg-blue-100 dark:bg-blue-900/40 flex items-center justify-center">
              <svg className="w-5 h-5 text-blue-600 dark:text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z" />
              </svg>
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-800 dark:text-gray-100 truncate">{resumeFile.original_filename}</p>
              <p className="text-xs text-gray-400">{formatDate(resumeFile.created_at)}</p>
            </div>
            {resumeFile.download_url && (
              <a
                href={resumeFile.download_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex-shrink-0 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
              >
                Download
              </a>
            )}
          </div>
        )}

        <div className="flex items-center gap-4 mb-3">
          <Button
            type="button"
            variant="secondary"
            size="md"
            className="rounded-full"
            onClick={() => fileInputRef.current?.click()}
            loading={uploadingResume}
          >
            {studentProfile?.resume_file_asset_id ? 'Replace resume' : 'Upload resume'}
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.doc,.docx"
            className="hidden"
            onChange={handleResumeChange}
            aria-label="Upload resume file"
          />
          {profile?.resume_extraction_status && (
            <span
              className={`text-xs font-semibold px-3 py-1 rounded-full ${extractionChip(profile.resume_extraction_status)}`}
            >
              {profile.resume_extraction_status}
            </span>
          )}
        </div>
        <p className="text-xs text-gray-400">Accepted formats: PDF, DOC, DOCX</p>

        {/* Extracted data accordion */}
        {profile?.resume_data && (
          <div className="mt-5 border border-blue-100 rounded-xl divide-y divide-blue-100 overflow-hidden">
            {(
              [
                { key: 'skills' as AccordionKey, label: 'Skills', data: profile.resume_data.skills },
                {
                  key: 'technologies' as AccordionKey,
                  label: 'Technologies',
                  data: profile.resume_data.technologies,
                },
                { key: 'projects' as AccordionKey, label: 'Projects', data: profile.resume_data.projects },
              ]
            ).map(({ key, label, data }) => (
              <div key={key as string}>
                <button
                  type="button"
                  className="w-full px-5 py-3 flex items-center justify-between text-left text-sm font-medium text-blue-900 dark:text-blue-200 hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
                  aria-expanded={openSection === key}
                  onClick={() => toggleSection(key)}
                >
                  {label}
                  <span className="text-blue-400 text-xs">{openSection === key ? '▲' : '▼'}</span>
                </button>
                {openSection === key && (
                  <div className="px-5 pb-4 bg-blue-50 dark:bg-blue-900/20">
                    <div className="flex flex-wrap gap-2 pt-2">
                      {data.map((item) => (
                        <span
                          key={item}
                          className="bg-blue-100 text-blue-700 text-xs font-semibold px-3 py-1 rounded-full"
                        >
                          {item}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
            <div>
              <button
                type="button"
                className="w-full px-5 py-3 flex items-center justify-between text-left text-sm font-medium text-blue-900 dark:text-blue-200 hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
                aria-expanded={openSection === 'experience'}
                onClick={() => toggleSection('experience')}
              >
                Experience
                <span className="text-blue-400 text-xs">
                  {openSection === 'experience' ? '▲' : '▼'}
                </span>
              </button>
              {openSection === 'experience' && (
                <div className="px-5 pb-4 bg-blue-50 space-y-3 pt-2">
                  {profile.resume_data.experience.map((exp, i) => (
                    <div key={`${exp.company}-${exp.title}-${i}`} className="border-l-2 border-blue-400 pl-3">
                      <p className="font-semibold text-sm text-blue-900 dark:text-blue-200">{exp.title}</p>
                      <p className="text-xs text-gray-500">{exp.company} · {exp.duration}</p>
                      <p className="text-sm text-gray-700 mt-1">{exp.description}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Group memberships */}
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 p-6 mb-6">
        <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Group memberships</h2>
        {!membershipsLoading && (memberships.length === 0 ? (
          <p className="text-sm text-gray-400 mb-4">No group memberships yet.</p>
        ) : (
          <ul className="divide-y divide-blue-50 dark:divide-gray-700 mb-5">
            {memberships.map((m) => (
              <li key={m.id} className="py-3">
                <div className="flex items-start justify-between">
                  <div>
                    <p className="font-semibold text-blue-900 dark:text-blue-200">{m.group_name}</p>
                    <p className="text-sm text-gray-500">
                      {m.session_name} · {m.institution_name}
                    </p>
                    <p className="text-xs text-gray-400">
                      {m.access_starts_at ? formatDate(m.access_starts_at) : '—'} – {m.access_ends_at ? formatDate(m.access_ends_at) : '—'}
                    </p>
                  </div>
                  <span
                    className={`text-xs font-semibold px-3 py-1 rounded-full ${membershipChip(m.status)}`}
                  >
                    {m.status}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        ))}
        <form onSubmit={handleRedeemKey} className="flex flex-col sm:flex-row sm:items-end gap-3">
          <div className="flex-1">
            <Input
              label="Redeem group key"
              value={groupKey}
              onChange={(e) => setGroupKey(e.target.value)}
              placeholder="Enter group key"
              error={redeemError instanceof Error ? redeemError.message : undefined}
            />
          </div>
          <Button
            type="submit"
            loading={redeemingKey}
            size="md"
            className="rounded-full mb-0.5"
            disabled={!groupKey.trim()}
          >
            Redeem
          </Button>
        </form>
      </div>

      {/* Job target */}
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 p-6">
        <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Job target</h2>
        {!targetLoading && (
          <>
            {jobTarget && (
              <div className="mb-4 px-4 py-3 bg-blue-50 dark:bg-blue-900/20 rounded-xl border border-blue-100 dark:border-blue-800">
                <p className="text-sm font-semibold text-blue-900 dark:text-blue-200">
                  Current target:{' '}
                  <span className="text-blue-600">{jobTarget.job_role_name}</span>
                </p>
              </div>
            )}
            <form onSubmit={handleSetTarget} className="space-y-4 max-w-sm">
              <Select
                label="Job role"
                value={selectedRole}
                onChange={(value) => setSelectedRole(value)}
                options={[
                  { value: '', label: 'Select a role…' },
                  ...jobRoles.map((r) => ({ value: r.id, label: r.name })),
                ]}
              />
              <div className="flex items-center gap-3">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  className="rounded-full"
                  onClick={() => jdInputRef.current?.click()}
                  loading={uploadingJd}
                >
                  Upload JD (optional)
                </Button>
                <input
                  ref={jdInputRef}
                  type="file"
                  accept=".pdf,.doc,.docx"
                  className="hidden"
                  onChange={handleJdChange}
                  aria-label="Upload job description file"
                />
              </div>
              <Button
                type="submit"
                loading={savingTarget}
                size="md"
                className="rounded-full"
                disabled={!selectedRole}
              >
                {jobTarget ? 'Update target' : 'Set target'}
              </Button>
            </form>
          </>
        )}
      </div>
    </PageContainer>

  )
}
