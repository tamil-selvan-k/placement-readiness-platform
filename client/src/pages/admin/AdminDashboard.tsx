import { Link } from 'react-router-dom'
import {
  Building2,
  Users,
  UserCheck,
  ArrowRightLeft,
  CreditCard,
  ChevronRight,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { useInstitutions, useAllUsers, useTransfers, useCreditUsage } from '../../hooks/useAdmin'

function statusChip(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'SUSPENDED':
      return 'bg-orange-100 text-orange-700'
    case 'ARCHIVED':
      return 'bg-gray-100 text-gray-700'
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

export default function AdminDashboard() {
  const { data: institutions, isLoading: instLoading } = useInstitutions()
  const { data: trainers, isLoading: trainersLoading } = useAllUsers('TRAINER')
  const { data: students, isLoading: studentsLoading } = useAllUsers('STUDENT')
  const { data: transfers, isLoading: transfersLoading } = useTransfers()
  const { data: usage, isLoading: usageLoading } = useCreditUsage()

  const pendingTransfers = transfers?.filter((t) => t.transfer_status === 'PENDING') ?? []

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="mb-8">
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
          Super Admin
        </p>
        <h1 className="text-3xl font-bold text-slate-900">Dashboard</h1>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-4 mb-8">
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-5">
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-50 rounded-xl">
              <Building2 className="w-4 h-4 text-blue-600" />
            </span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
              Institutions
            </p>
          </div>
          {instLoading ? (
            <Spinner size="sm" />
          ) : (
            <p className="text-3xl font-bold text-slate-900">{institutions?.length ?? 0}</p>
          )}
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-5">
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-50 rounded-xl">
              <UserCheck className="w-4 h-4 text-blue-600" />
            </span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
              Trainers
            </p>
          </div>
          {trainersLoading ? (
            <Spinner size="sm" />
          ) : (
            <p className="text-3xl font-bold text-slate-900">{trainers?.length ?? 0}</p>
          )}
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-5">
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-50 rounded-xl">
              <Users className="w-4 h-4 text-blue-600" />
            </span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
              Students
            </p>
          </div>
          {studentsLoading ? (
            <Spinner size="sm" />
          ) : (
            <p className="text-3xl font-bold text-slate-900">{students?.length ?? 0}</p>
          )}
        </div>

        <div
          className={`rounded-2xl shadow-sm p-5 ${
            pendingTransfers.length > 0
              ? 'bg-amber-50 border border-amber-100'
              : 'bg-white border border-slate-100'
          }`}
        >
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-amber-100 rounded-xl">
              <ArrowRightLeft className="w-4 h-4 text-amber-600" />
            </span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
              Pending Transfers
            </p>
          </div>
          {transfersLoading ? (
            <Spinner size="sm" />
          ) : (
            <p className="text-3xl font-bold text-slate-900">{pendingTransfers.length}</p>
          )}
          {pendingTransfers.length > 0 && (
            <Link
              to="/admin/transfers"
              className="text-sm text-amber-600 hover:text-amber-800 underline mt-2 block"
            >
              Review →
            </Link>
          )}
        </div>

        <div className="bg-blue-800 rounded-2xl shadow-sm p-5 text-white">
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-700 rounded-xl">
              <CreditCard className="w-4 h-4 text-blue-200" />
            </span>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">
              Credits Debited
            </p>
          </div>
          {usageLoading ? (
            <Spinner size="sm" />
          ) : (
            <p className="text-3xl font-bold">{usage?.total_credits_debited ?? 0}</p>
          )}
          <Link
            to="/admin/analytics"
            className="text-sm text-blue-200 hover:text-white underline mt-2 block"
          >
            Analytics →
          </Link>
        </div>
      </div>

      {/* Quick links */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8">
        {[
          { label: 'Institutions', to: '/admin/institutions' },
          { label: 'Trainers', to: '/admin/trainers' },
          { label: 'Transfers', to: '/admin/transfers' },
          { label: 'Question Banks', to: '/admin/questions' },
          { label: 'Rubrics', to: '/admin/rubrics' },
          { label: 'Configurations', to: '/admin/configurations' },
          { label: 'Analytics', to: '/admin/analytics' },
        ].map((link) => (
          <Link
            key={link.to}
            to={link.to}
            className="bg-white rounded-xl border border-slate-100 px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:border-blue-200 flex items-center justify-between"
          >
            {link.label}
            <ChevronRight className="w-4 h-4 text-slate-400" />
          </Link>
        ))}
      </div>

      {/* Recent institutions */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">Recent Institutions</h2>
          <Link
            to="/admin/institutions"
            className="text-sm text-blue-600 hover:underline font-medium"
          >
            View all →
          </Link>
        </div>
        {instLoading ? (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        ) : !institutions?.length ? (
          <p className="text-gray-400 text-sm">No institutions yet.</p>
        ) : (
          <ul className="divide-y divide-slate-50">
            {institutions.slice(0, 5).map((inst) => (
              <li key={inst.id} className="py-3 flex items-center justify-between">
                <div>
                  <p className="font-medium text-slate-900">{inst.name}</p>
                  <p className="text-xs text-slate-500">
                    {inst.slug} · {inst.institution_type ?? 'No type'} · {formatDate(inst.created_at)}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(inst.institution_status)}`}
                  >
                    {inst.institution_status}
                  </span>
                  <Link to={`/admin/institutions/${inst.id}`}>
                    <ChevronRight className="w-4 h-4 text-slate-400" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </PageContainer>
  )
}
