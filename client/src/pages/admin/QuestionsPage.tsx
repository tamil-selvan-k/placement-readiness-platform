import { useState } from 'react'
import { BookOpen, HelpCircle } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { EmptyState } from '../../components/ui/EmptyState'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  useQuestionBanks,
  useCreateQuestionBank,
  usePublishQuestionBank,
  useArchiveQuestionBank,
  useQuestions,
  useCreateQuestion,
} from '../../hooks/useAdmin'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

type Tab = 'banks' | 'questions'

function QuestionsPageSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="animate-pulse flex gap-1 mb-6 border-b border-slate-200">
        <Skeleton className="h-9 w-32 rounded-t-md" />
        <Skeleton className="h-9 w-32 rounded-t-md" />
      </div>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <SkeletonTable rows={5} cols={4} />
      </div>
    </PageContainer>
  )
}

function bankStatusChip(status: string): string {
  switch (status) {
    case 'DRAFT':
      return 'bg-gray-100 text-gray-700'
    case 'PUBLISHED':
      return 'bg-green-100 text-green-700'
    case 'ARCHIVED':
      return 'bg-amber-100 text-amber-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function questionStatusChip(status: string): string {
  switch (status) {
    case 'DRAFT':
      return 'bg-gray-100 text-gray-700'
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'ARCHIVED':
      return 'bg-amber-100 text-amber-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function difficultyChip(level: string): string {
  switch (level) {
    case 'EASY':
      return 'bg-teal-100 text-teal-700'
    case 'MEDIUM':
      return 'bg-blue-100 text-blue-700'
    case 'HARD':
      return 'bg-red-100 text-red-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export default function QuestionsPage() {
  const [activeTab, setActiveTab] = useState<Tab>('banks')

  // Question banks
  const { data: banks, isLoading: banksLoading } = useQuestionBanks()
  const createBank = useCreateQuestionBank()
  const publishBank = usePublishQuestionBank()
  const archiveBank = useArchiveQuestionBank()

  const [bankOpen, setBankOpen] = useState(false)
  const [bankForm, setBankForm] = useState({
    name: '',
    description: '',
    scope_type: 'GLOBAL',
  })
  const [bankError, setBankError] = useState('')

  function handleBankSubmit(e: React.FormEvent) {
    e.preventDefault()
    setBankError('')
    if (!bankForm.name.trim()) {
      setBankError('Name is required.')
      return
    }
    createBank.mutate(
      {
        name: bankForm.name.trim(),
        description: bankForm.description.trim() || undefined,
        scope_type: bankForm.scope_type,
      },
      {
        onSuccess: () => {
          setBankOpen(false)
          setBankForm({ name: '', description: '', scope_type: 'GLOBAL' })
        },
        onError: () => setBankError('Failed to create question bank.'),
      }
    )
  }

  // Questions
  const { data: questions, isLoading: questionsLoading } = useQuestions()
  const createQuestion = useCreateQuestion()

  const [questionOpen, setQuestionOpen] = useState(false)
  const [questionForm, setQuestionForm] = useState({
    question_key: '',
    question_type: 'TECHNICAL',
    question_text: '',
    difficulty_level: 'MEDIUM',
  })
  const [questionError, setQuestionError] = useState('')

  function handleQuestionSubmit(e: React.FormEvent) {
    e.preventDefault()
    setQuestionError('')
    if (!questionForm.question_key.trim() || !questionForm.question_text.trim()) {
      setQuestionError('Question key and text are required.')
      return
    }
    createQuestion.mutate(
      {
        question_key: questionForm.question_key.trim(),
        question_type: questionForm.question_type,
        question_text: questionForm.question_text.trim(),
        difficulty_level: questionForm.difficulty_level,
      },
      {
        onSuccess: () => {
          setQuestionOpen(false)
          setQuestionForm({
            question_key: '',
            question_type: 'TECHNICAL',
            question_text: '',
            difficulty_level: 'MEDIUM',
          })
        },
        onError: () => setQuestionError('Failed to create question.'),
      }
    )
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: 'banks', label: 'Question Banks' },
    { key: 'questions', label: 'Questions' },
  ]

  if (banksLoading || questionsLoading) return <QuestionsPageSkeleton />

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Question Bank" subtitle="Manage interview questions across all job roles and domains" />

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Questions sections"
        className="flex gap-1 mb-6 border-b border-slate-200"
      >
        {tabs.map((tab) => (
          <button
            key={tab.key}
            role="tab"
            id={`qtab-${tab.key}`}
            aria-selected={activeTab === tab.key}
            aria-controls={`qpanel-${tab.key}`}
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

      {/* Question Banks tab */}
      {activeTab === 'banks' && (
        <div role="tabpanel" id="qpanel-banks" aria-labelledby="qtab-banks">
          <div className="flex justify-end mb-4">
            <Button onClick={() => setBankOpen(true)}>
              <BookOpen className="w-4 h-4 mr-1" />
              New Bank
            </Button>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
            {!banksLoading && (!banks?.length ? (
              <EmptyState
                icon={BookOpen}
                title="No question banks yet"
                description="Create a question bank to organise your interview questions."
                action={{ label: 'New Bank', onClick: () => setBankOpen(true) }}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-100">
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Name</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Scope</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Status</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Version</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Created</th>
                      <th className="px-6 py-3" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-50">
                    {banks.map((bank) => (
                      <tr key={bank.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                        <td className="px-6 py-4">
                          <p className="font-medium text-slate-900 dark:text-gray-100">{bank.name}</p>
                          {bank.description && (
                            <p className="text-xs text-slate-500 truncate max-w-xs">{bank.description}</p>
                          )}
                        </td>
                        <td className="px-6 py-4 text-slate-600">{bank.scope_type}</td>
                        <td className="px-6 py-4">
                          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${bankStatusChip(bank.bank_status)}`}>
                            {bank.bank_status}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-slate-500">v{bank.version_number}</td>
                        <td className="px-6 py-4 text-slate-500">{formatDate(bank.created_at)}</td>
                        <td className="px-6 py-4 text-right">
                          <div className="flex items-center justify-end gap-2">
                            {bank.bank_status === 'DRAFT' && (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => publishBank.mutate(bank.id)}
                                disabled={publishBank.isPending}
                              >
                                Publish
                              </Button>
                            )}
                            {bank.bank_status === 'PUBLISHED' && (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => archiveBank.mutate(bank.id)}
                                disabled={archiveBank.isPending}
                              >
                                Archive
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Questions tab */}
      {activeTab === 'questions' && (
        <div role="tabpanel" id="qpanel-questions" aria-labelledby="qtab-questions">
          <div className="flex justify-end mb-4">
            <Button onClick={() => setQuestionOpen(true)}>
              <HelpCircle className="w-4 h-4 mr-1" />
              New Question
            </Button>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
            {!questionsLoading && (!questions?.length ? (
              <EmptyState
                icon={HelpCircle}
                title="No questions yet"
                description="Create questions to add to your question banks."
                action={{ label: 'New Question', onClick: () => setQuestionOpen(true) }}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-100">
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Question</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Type</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Difficulty</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Status</th>
                      <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-50">
                    {questions.map((q) => (
                      <tr key={q.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                        <td className="px-6 py-4">
                          <p className="font-medium text-slate-900 dark:text-gray-100 truncate max-w-sm">{q.question_text}</p>
                          <p className="text-xs text-slate-400 font-mono">{q.question_key}</p>
                        </td>
                        <td className="px-6 py-4 text-slate-600">{q.question_type}</td>
                        <td className="px-6 py-4">
                          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${difficultyChip(q.difficulty_level)}`}>
                            {q.difficulty_level}
                          </span>
                        </td>
                        <td className="px-6 py-4">
                          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${questionStatusChip(q.question_status)}`}>
                            {q.question_status}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-slate-500">{formatDate(q.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Create question bank modal */}
      <Modal
        isOpen={bankOpen}
        onClose={() => {
          setBankOpen(false)
          setBankError('')
        }}
        title="New Question Bank"
      >
        <form onSubmit={handleBankSubmit} className="space-y-4">
          <Input
            label="Name"
            value={bankForm.name}
            onChange={(e) => setBankForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="SWE Technical Questions"
            required
          />
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Description (optional)</label>
            <textarea
              value={bankForm.description}
              onChange={(e) => setBankForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Questions for software engineering interviews"
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-none"
              rows={3}
            />
          </div>
          <CustomSelect
            label="Scope"
            value={bankForm.scope_type}
            onChange={(val) => setBankForm((f) => ({ ...f, scope_type: val }))}
            options={[
              { value: 'GLOBAL', label: 'GLOBAL' },
              { value: 'INSTITUTION', label: 'INSTITUTION' },
            ]}
          />
          {bankError && <p className="text-sm text-red-600">{bankError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setBankOpen(false)
                setBankError('')
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createBank.isPending}>
              {createBank.isPending ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Create question modal */}
      <Modal
        isOpen={questionOpen}
        onClose={() => {
          setQuestionOpen(false)
          setQuestionError('')
        }}
        title="New Question"
        size="lg"
      >
        <form onSubmit={handleQuestionSubmit} className="space-y-4">
          <Input
            label="Question Key"
            value={questionForm.question_key}
            onChange={(e) => setQuestionForm((f) => ({ ...f, question_key: e.target.value }))}
            placeholder="swe-technical-01"
            required
          />
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Question Text</label>
            <textarea
              value={questionForm.question_text}
              onChange={(e) => setQuestionForm((f) => ({ ...f, question_text: e.target.value }))}
              placeholder="Explain the difference between a stack and a queue."
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-none"
              rows={4}
              required
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <CustomSelect
              label="Type"
              value={questionForm.question_type}
              onChange={(val) => setQuestionForm((f) => ({ ...f, question_type: val }))}
              options={[
                { value: 'TECHNICAL', label: 'TECHNICAL' },
                { value: 'BEHAVIOURAL', label: 'BEHAVIOURAL' },
                { value: 'COMMUNICATION', label: 'COMMUNICATION' },
                { value: 'CODING', label: 'CODING' },
                { value: 'SYSTEM_DESIGN', label: 'SYSTEM_DESIGN' },
              ]}
            />
            <CustomSelect
              label="Difficulty"
              value={questionForm.difficulty_level}
              onChange={(val) => setQuestionForm((f) => ({ ...f, difficulty_level: val }))}
              options={[
                { value: 'EASY', label: 'EASY' },
                { value: 'MEDIUM', label: 'MEDIUM' },
                { value: 'HARD', label: 'HARD' },
              ]}
            />
          </div>
          {questionError && <p className="text-sm text-red-600">{questionError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setQuestionOpen(false)
                setQuestionError('')
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createQuestion.isPending}>
              {createQuestion.isPending ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
