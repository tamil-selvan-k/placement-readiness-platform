import { useState } from 'react'
import { Settings, CreditCard } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  useResolvedConfig,
  useCreateInterviewConfig,
  useCreditPolicy,
  useCreateCreditPolicy,
} from '../../hooks/useAdmin'
import { Skeleton, SkeletonHero } from '../../components/ui/Skeleton'

type Tab = 'interview' | 'credit'

function ConfigurationsSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="animate-pulse flex gap-1 mb-6 border-b border-slate-200">
        <Skeleton className="h-9 w-32 rounded-t-md" />
        <Skeleton className="h-9 w-32 rounded-t-md" />
      </div>
      <div className="bg-white dark:bg-gray-800 rounded-2xl p-6 space-y-4">
        <Skeleton className="h-5 w-48 mb-4" />
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="flex items-center justify-between">
            <Skeleton className="h-4 w-40" />
            <Skeleton className="h-6 w-12 rounded-full" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

export default function ConfigurationsPage() {
  const [activeTab, setActiveTab] = useState<Tab>('interview')

  // Interview config
  const { data: resolvedConfig, isLoading: configLoading, error: configError } = useResolvedConfig('GLOBAL')
  const createConfig = useCreateInterviewConfig()

  const [configOpen, setConfigOpen] = useState(false)
  const [configForm, setConfigForm] = useState({
    name: '',
    default_duration_minutes: '60',
    difficulty_level: 'MEDIUM',
    technical_enabled: true,
    communication_enabled: true,
    coding_enabled: true,
    system_design_enabled: true,
    behavioural_enabled: true,
    core_concepts_enabled: true,
  })
  const [configError2, setConfigError2] = useState('')

  function handleConfigSubmit(e: React.FormEvent) {
    e.preventDefault()
    setConfigError2('')
    if (!configForm.name.trim()) {
      setConfigError2('Name is required.')
      return
    }
    createConfig.mutate(
      {
        name: configForm.name.trim(),
        scope_type: 'GLOBAL',
        default_duration_minutes: parseInt(configForm.default_duration_minutes, 10) || 60,
        difficulty_level: configForm.difficulty_level,
        technical_enabled: configForm.technical_enabled,
        communication_enabled: configForm.communication_enabled,
        coding_enabled: configForm.coding_enabled,
        system_design_enabled: configForm.system_design_enabled,
        behavioural_enabled: configForm.behavioural_enabled,
        core_concepts_enabled: configForm.core_concepts_enabled,
      },
      {
        onSuccess: () => {
          setConfigOpen(false)
          setConfigForm({
            name: '',
            default_duration_minutes: '60',
            difficulty_level: 'MEDIUM',
            technical_enabled: true,
            communication_enabled: true,
            coding_enabled: true,
            system_design_enabled: true,
            behavioural_enabled: true,
            core_concepts_enabled: true,
          })
        },
        onError: () => setConfigError2('Failed to create configuration.'),
      }
    )
  }

  // Credit policy
  const { data: policy, isLoading: policyLoading } = useCreditPolicy()
  const createPolicy = useCreateCreditPolicy()

  const [policyOpen, setPolicyOpen] = useState(false)
  const [policyForm, setPolicyForm] = useState({
    initial_self_service_credits: '',
    change_reason: '',
  })
  const [policyError, setPolicyError] = useState('')

  function handlePolicySubmit(e: React.FormEvent) {
    e.preventDefault()
    setPolicyError('')
    const credits = parseInt(policyForm.initial_self_service_credits, 10)
    if (!credits || credits < 1) {
      setPolicyError('Enter a valid credits amount (minimum 1).')
      return
    }
    createPolicy.mutate(
      {
        initial_self_service_credits: credits,
        change_reason: policyForm.change_reason.trim() || undefined,
      },
      {
        onSuccess: () => {
          setPolicyOpen(false)
          setPolicyForm({ initial_self_service_credits: '', change_reason: '' })
        },
        onError: () => setPolicyError('Failed to create policy version.'),
      }
    )
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: 'interview', label: 'Interview Config' },
    { key: 'credit', label: 'Credit Policy' },
  ]

  if (configLoading || policyLoading) return <ConfigurationsSkeleton />

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Configurations" subtitle="Platform-wide configuration: credit policies, interview settings, and more" />

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Configuration sections"
        className="flex gap-1 mb-6 border-b border-slate-200"
      >
        {tabs.map((tab) => (
          <button
            key={tab.key}
            role="tab"
            id={`ctab-${tab.key}`}
            aria-selected={activeTab === tab.key}
            aria-controls={`cpanel-${tab.key}`}
            tabIndex={activeTab === tab.key ? 0 : -1}
            onClick={() => setActiveTab(tab.key)}
            onKeyDown={(e) => {
              const idx = tabs.findIndex((t) => t.key === activeTab)
              if (e.key === 'ArrowRight') setActiveTab(tabs[(idx + 1) % tabs.length].key)
              else if (e.key === 'ArrowLeft') setActiveTab(tabs[(idx - 1 + tabs.length) % tabs.length].key)
            }}
            className={`px-4 py-2 text-sm font-medium rounded-t-md transition-colors outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
              activeTab === tab.key
                ? 'text-blue-600 border-b-2 border-blue-600 bg-white'
                : 'text-slate-500 hover:text-slate-700 dark:text-gray-200'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Interview Config tab */}
      {activeTab === 'interview' && (
        <div role="tabpanel" id="cpanel-interview" aria-labelledby="ctab-interview" className="space-y-6">
          <div className="flex justify-end">
            <Button onClick={() => setConfigOpen(true)}>
              <Settings className="w-4 h-4 mr-1" />
              Create Global Configuration
            </Button>
          </div>

          {/* Resolved config card */}
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
            <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Resolved Global Configuration</h2>
            {!configLoading && (
              configError ? (
              <EmptyState
                icon={Settings}
                title="No global configuration"
                description="No global interview configuration has been created yet."
                action={{ label: 'Create Global Config', onClick: () => setConfigOpen(true) }}
              />
            ) : resolvedConfig ? (
              <dl className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Name</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.name}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Scope</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.effective_scope}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Duration</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.default_duration_minutes} min</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Difficulty</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.difficulty_level}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Max Follow-ups / Q</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.max_followups_per_question}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Max Follow-ups / Section</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">{resolvedConfig.max_followups_per_section}</dd>
                </div>
                <div className="col-span-full">
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">Sections</dt>
                  <dd className="flex flex-wrap gap-2">
                    {[
                      { key: 'technical_enabled', label: 'Technical' },
                      { key: 'communication_enabled', label: 'Communication' },
                      { key: 'coding_enabled', label: 'Coding' },
                      { key: 'system_design_enabled', label: 'System Design' },
                      { key: 'behavioural_enabled', label: 'Behavioural' },
                      { key: 'core_concepts_enabled', label: 'Core Concepts' },
                    ].map(({ key, label }) => (
                      <span
                        key={key}
                        className={`text-xs font-semibold px-3 py-1 rounded-full ${
                          resolvedConfig[key as keyof typeof resolvedConfig]
                            ? 'bg-green-100 text-green-700'
                            : 'bg-gray-100 text-gray-400'
                        }`}
                      >
                        {label}
                      </span>
                    ))}
                  </dd>
                </div>
              </dl>
            ) : null
            )}
          </div>
        </div>
      )}

      {/* Credit Policy tab */}
      {activeTab === 'credit' && (
        <div role="tabpanel" id="cpanel-credit" aria-labelledby="ctab-credit" className="space-y-6">
          <div className="flex justify-end">
            <Button onClick={() => setPolicyOpen(true)}>
              <CreditCard className="w-4 h-4 mr-1" />
              Create New Version
            </Button>
          </div>

          <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
            <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Current Credit Policy</h2>
            {!policyLoading && (!policy ? (
              <EmptyState
                icon={CreditCard}
                title="No credit policy"
                description="No credit policy has been created yet."
                action={{ label: 'Create Policy', onClick: () => setPolicyOpen(true) }}
              />
            ) : (
              <dl className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Version</dt>
                  <dd className="text-3xl font-bold text-slate-900 dark:text-gray-100">v{policy.version_number}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">
                    Initial Self-Service Credits
                  </dt>
                  <dd className="text-3xl font-bold text-blue-600">{policy.initial_self_service_credits}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Created</dt>
                  <dd className="text-sm text-slate-700 dark:text-gray-200">
                    {new Date(policy.created_at).toLocaleDateString()}
                  </dd>
                </div>
                {policy.change_reason && (
                  <div>
                    <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Change Reason</dt>
                    <dd className="text-sm text-slate-700 dark:text-gray-200">{policy.change_reason}</dd>
                  </div>
                )}
              </dl>
            ))}
          </div>
        </div>
      )}

      {/* Create interview config modal */}
      <Modal
        isOpen={configOpen}
        onClose={() => {
          setConfigOpen(false)
          setConfigError2('')
          setConfigForm({ name: '', default_duration_minutes: '60', difficulty_level: 'MEDIUM', technical_enabled: true, communication_enabled: true, coding_enabled: true, system_design_enabled: true, behavioural_enabled: true, core_concepts_enabled: true })
        }}
        title="Create Global Configuration"
        size="lg"
      >
        <form onSubmit={handleConfigSubmit} className="space-y-4">
          <Input
            label="Name"
            value={configForm.name}
            onChange={(e) => setConfigForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="Global Config v1"
            required
          />
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Duration (minutes)"
              type="number"
              value={configForm.default_duration_minutes}
              onChange={(e) =>
                setConfigForm((f) => ({ ...f, default_duration_minutes: e.target.value }))
              }
              min="10"
              max="180"
            />
            <CustomSelect
              label="Difficulty"
              value={configForm.difficulty_level}
              onChange={(val) => setConfigForm((f) => ({ ...f, difficulty_level: val }))}
              options={[
                { value: 'EASY', label: 'EASY' },
                { value: 'MEDIUM', label: 'MEDIUM' },
                { value: 'HARD', label: 'HARD' },
              ]}
            />
          </div>
          <div>
            <p className="text-sm font-medium text-gray-700 mb-2">Sections</p>
            <div className="grid grid-cols-2 gap-2">
              {[
                { key: 'technical_enabled', label: 'Technical' },
                { key: 'communication_enabled', label: 'Communication' },
                { key: 'coding_enabled', label: 'Coding' },
                { key: 'system_design_enabled', label: 'System Design' },
                { key: 'behavioural_enabled', label: 'Behavioural' },
                { key: 'core_concepts_enabled', label: 'Core Concepts' },
              ].map(({ key, label }) => (
                <label key={key} className="flex items-center gap-2 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={configForm[key as keyof typeof configForm] as boolean}
                    onChange={(e) =>
                      setConfigForm((f) => ({ ...f, [key]: e.target.checked }))
                    }
                    className="rounded"
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>
          {configError2 && <p className="text-sm text-red-600">{configError2}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setConfigOpen(false)
                setConfigError2('')
                setConfigForm({ name: '', default_duration_minutes: '60', difficulty_level: 'MEDIUM', technical_enabled: true, communication_enabled: true, coding_enabled: true, system_design_enabled: true, behavioural_enabled: true, core_concepts_enabled: true })
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createConfig.isPending}>
              {createConfig.isPending ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Create credit policy modal */}
      <Modal
        isOpen={policyOpen}
        onClose={() => {
          setPolicyOpen(false)
          setPolicyError('')
          setPolicyForm({ initial_self_service_credits: '', change_reason: '' })
        }}
        title="Create New Credit Policy Version"
        size="sm"
      >
        <form onSubmit={handlePolicySubmit} className="space-y-4">
          <Input
            label="Initial Self-Service Credits"
            type="number"
            value={policyForm.initial_self_service_credits}
            onChange={(e) =>
              setPolicyForm((f) => ({ ...f, initial_self_service_credits: e.target.value }))
            }
            min="1"
            max="100"
            required
          />
          <Input
            label="Change Reason (optional)"
            value={policyForm.change_reason}
            onChange={(e) =>
              setPolicyForm((f) => ({ ...f, change_reason: e.target.value }))
            }
            placeholder="Increased for new semester"
          />
          {policyError && <p className="text-sm text-red-600">{policyError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setPolicyOpen(false)
                setPolicyError('')
                setPolicyForm({ initial_self_service_credits: '', change_reason: '' })
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createPolicy.isPending}>
              {createPolicy.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
