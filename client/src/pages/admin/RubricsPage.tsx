import { useState } from 'react'
import { ClipboardList, Plus, Trash2 } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { EmptyState } from '../../components/ui/EmptyState'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import {
  useRubrics,
  useCreateRubric,
  usePublishRubric,
  useArchiveRubric,
} from '../../hooks/useAdmin'
import type { RubricDimensionInput } from '../../hooks/useAdmin'
import { SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function RubricsPageSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <SkeletonTable rows={4} cols={4} />
      </div>
    </PageContainer>
  )
}

function statusChip(status: string): string {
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

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

const emptyDimension = (): RubricDimensionInput => ({
  dimension_code: '',
  name: '',
  max_score: 10,
  weight: 1,
  evaluation_criteria: '',
})

export default function RubricsPage() {
  const { data: rubrics, isLoading } = useRubrics()
  const createRubric = useCreateRubric()
  const publishRubric = usePublishRubric()
  const archiveRubric = useArchiveRubric()

  const [createOpen, setCreateOpen] = useState(false)
  const [form, setForm] = useState({
    name: '',
    dimensions: [emptyDimension()],
  })
  const [createError, setCreateError] = useState('')

  function updateDimension(index: number, field: keyof RubricDimensionInput, value: string | number) {
    setForm((f) => {
      const dims = [...f.dimensions]
      dims[index] = { ...dims[index], [field]: value }
      return { ...f, dimensions: dims }
    })
  }

  function addDimension() {
    setForm((f) => ({ ...f, dimensions: [...f.dimensions, emptyDimension()] }))
  }

  function removeDimension(index: number) {
    setForm((f) => ({
      ...f,
      dimensions: f.dimensions.filter((_, i) => i !== index),
    }))
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setCreateError('')
    if (!form.name.trim()) {
      setCreateError('Name is required.')
      return
    }
    if (!form.dimensions.length) {
      setCreateError('At least one dimension is required.')
      return
    }
    for (const dim of form.dimensions) {
      if (!dim.dimension_code.trim() || !dim.name.trim() || !dim.evaluation_criteria.trim()) {
        setCreateError('All dimension fields are required.')
        return
      }
    }
    createRubric.mutate(
      {
        name: form.name.trim(),
        dimensions: form.dimensions.map((d) => ({
          ...d,
          max_score: Number(d.max_score),
          weight: Number(d.weight),
        })),
      },
      {
        onSuccess: () => {
          setCreateOpen(false)
          setForm({ name: '', dimensions: [emptyDimension()] })
        },
        onError: () => setCreateError('Failed to create rubric.'),
      }
    )
  }

  if (isLoading) return <RubricsPageSkeleton />

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Evaluation Rubrics" subtitle="Configure scoring dimensions and weights for interview evaluation">
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4" />
          New Rubric
        </button>
      </PageHero>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
        {!isLoading && (!rubrics?.length ? (
          <EmptyState
            icon={ClipboardList}
            title="No rubrics yet"
            description="Create evaluation rubrics to score interview responses."
            action={{ label: 'New Rubric', onClick: () => setCreateOpen(true) }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Name</th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Status</th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Revision</th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Dimensions</th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">Created</th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {rubrics.map((rubric) => (
                  <tr key={rubric.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                    <td className="px-6 py-4 font-medium text-slate-900 dark:text-gray-100">{rubric.name}</td>
                    <td className="px-6 py-4">
                      <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(rubric.rubric_status)}`}>
                        {rubric.rubric_status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-500">r{rubric.revision_number}</td>
                    <td className="px-6 py-4 text-slate-500">
                      {Array.isArray(rubric.dimensions) ? rubric.dimensions.length : '—'}
                    </td>
                    <td className="px-6 py-4 text-slate-500">{formatDate(rubric.created_at)}</td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        {rubric.rubric_status === 'DRAFT' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => publishRubric.mutate(rubric.id)}
                            disabled={publishRubric.isPending}
                          >
                            Publish
                          </Button>
                        )}
                        {rubric.rubric_status === 'PUBLISHED' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => archiveRubric.mutate(rubric.id)}
                            disabled={archiveRubric.isPending}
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

      <Modal
        isOpen={createOpen}
        onClose={() => {
          setCreateOpen(false)
          setCreateError('')
          setForm({ name: '', dimensions: [emptyDimension()] })
        }}
        title="New Evaluation Rubric"
        size="xl"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Rubric Name"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="SWE Interview Rubric v1"
            required
          />

          <div>
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm font-medium text-gray-700">Dimensions</p>
              <Button type="button" size="sm" variant="secondary" onClick={addDimension}>
                <Plus className="w-4 h-4 mr-1" />
                Add Dimension
              </Button>
            </div>
            <div className="space-y-4">
              {form.dimensions.map((dim, i) => (
                <div
                  key={i}
                  className="border border-slate-200 rounded-xl p-4 space-y-3 relative"
                >
                  {form.dimensions.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeDimension(i)}
                      className="absolute top-3 right-3 text-slate-400 hover:text-red-500"
                      aria-label="Remove dimension"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                  <div className="grid grid-cols-2 gap-3">
                    <Input
                      label="Dimension Code"
                      value={dim.dimension_code}
                      onChange={(e) => updateDimension(i, 'dimension_code', e.target.value)}
                      placeholder="TECHNICAL"
                      required
                    />
                    <Input
                      label="Name"
                      value={dim.name}
                      onChange={(e) => updateDimension(i, 'name', e.target.value)}
                      placeholder="Technical Knowledge"
                      required
                    />
                    <Input
                      label="Max Score"
                      type="number"
                      value={String(dim.max_score)}
                      onChange={(e) => updateDimension(i, 'max_score', parseFloat(e.target.value))}
                      min="1"
                      required
                    />
                    <Input
                      label="Weight"
                      type="number"
                      value={String(dim.weight)}
                      onChange={(e) => updateDimension(i, 'weight', parseFloat(e.target.value))}
                      min="0"
                      step="0.1"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Evaluation Criteria</label>
                    <textarea
                      value={dim.evaluation_criteria}
                      onChange={(e) => updateDimension(i, 'evaluation_criteria', e.target.value)}
                      placeholder="Describe how this dimension is evaluated…"
                      className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-none"
                      rows={2}
                      required
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {createError && <p className="text-sm text-red-600">{createError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setCreateOpen(false)
                setCreateError('')
                setForm({ name: '', dimensions: [emptyDimension()] })
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createRubric.isPending}>
              {createRubric.isPending ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
