import { Link } from 'react-router-dom'
import { UserCheck, ChevronRight } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { EmptyState } from '../../components/ui/EmptyState'
import { Button } from '../../components/ui/Button'
import { useAllUsers, useUpdateUserStatus } from '../../hooks/useAdmin'

function statusChip(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'SUSPENDED':
      return 'bg-orange-100 text-orange-700'
    case 'PENDING_VERIFICATION':
      return 'bg-blue-100 text-blue-700'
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

function TrainerRow({ trainer }: { trainer: { id: string; display_name: string; email: string; account_status: string; created_at: string } }) {
  const updateStatus = useUpdateUserStatus(trainer.id)

  function toggle() {
    const next = trainer.account_status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE'
    updateStatus.mutate({ account_status: next })
  }

  return (
    <tr className="hover:bg-slate-50 transition-colors">
      <td className="px-6 py-4 font-medium text-slate-900">{trainer.display_name}</td>
      <td className="px-6 py-4 text-slate-600">{trainer.email}</td>
      <td className="px-6 py-4">
        <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(trainer.account_status)}`}>
          {trainer.account_status}
        </span>
      </td>
      <td className="px-6 py-4 text-slate-500">{formatDate(trainer.created_at)}</td>
      <td className="px-6 py-4 text-right">
        <div className="flex items-center justify-end gap-2">
          <Button
            size="sm"
            variant={trainer.account_status === 'ACTIVE' ? 'danger' : 'secondary'}
            onClick={toggle}
            disabled={updateStatus.isPending}
          >
            {trainer.account_status === 'ACTIVE' ? 'Suspend' : 'Reactivate'}
          </Button>
          <Link to={`/admin/trainers/${trainer.id}`}>
            <ChevronRight className="w-4 h-4 text-slate-400" />
          </Link>
        </div>
      </td>
    </tr>
  )
}

export default function TrainersPage() {
  const { data: trainers, isLoading } = useAllUsers('TRAINER')

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="mb-6">
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
          Super Admin
        </p>
        <h1 className="text-3xl font-bold text-slate-900">Trainers</h1>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
        {isLoading ? (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        ) : !trainers?.length ? (
          <EmptyState
            icon={UserCheck}
            title="No trainers yet"
            description="Trainer accounts will appear here once created."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Name
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Email
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Created
                  </th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {trainers.map((trainer) => (
                  <TrainerRow key={trainer.id} trainer={trainer} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </PageContainer>
  )
}
