import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, ChevronRight } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { EmptyState } from '../../components/ui/EmptyState'
import { UserCheck } from 'lucide-react'
import { useAllUsers, useUpdateUserStatus } from '../../hooks/useAdmin'
import type { AdminUser } from '../../hooks/useAdmin'
import { CustomSelect } from '../../components/ui/CustomSelect'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function TrainersPageSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="animate-pulse flex flex-col sm:flex-row items-start sm:items-center gap-3 mb-4">
        <Skeleton className="h-9 flex-1 max-w-sm rounded-lg" />
        <Skeleton className="h-9 w-32 rounded-lg" />
      </div>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <SkeletonTable rows={5} cols={5} />
      </div>
    </PageContainer>
  )
}

function getRoleLabel(roles: string[]): string {
  if (roles.includes('SUPER_ADMIN')) return 'Super Admin'
  if (roles.includes('ADMIN')) return 'Admin'
  if (roles.includes('TRAINER')) return 'Trainer'
  return roles[0] ?? 'Unknown'
}

function ActiveToggle({ isActive, onToggle, disabled }: { isActive: boolean; onToggle: () => void; disabled: boolean }) {
  return (
    <button
      onClick={onToggle}
      disabled={disabled}
      aria-label={isActive ? 'Deactivate user' : 'Activate user'}
      className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 disabled:opacity-50 ${
        isActive ? 'bg-blue-600' : 'bg-gray-300'
      }`}
    >
      <span
        className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
          isActive ? 'translate-x-6' : 'translate-x-1'
        }`}
      />
    </button>
  )
}

function TrainerRow({ trainer }: { trainer: AdminUser }) {
  const updateStatus = useUpdateUserStatus(trainer.id)
  const isActive = trainer.account_status === 'ACTIVE'

  function toggle() {
    const next = isActive ? 'SUSPENDED' : 'ACTIVE'
    updateStatus.mutate({ account_status: next })
  }

  return (
    <tr className="hover:bg-slate-50 dark:hover:bg-gray-700/40 transition-colors">
      <td className="px-6 py-4 font-medium text-slate-900 dark:text-gray-100">{trainer.display_name}</td>
      <td className="px-6 py-4">
        <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-blue-50 text-blue-700">
          {getRoleLabel(trainer.roles)}
        </span>
      </td>
      <td className="px-6 py-4 text-slate-500 text-sm">{trainer.email}</td>
      <td className="px-6 py-4">
        <ActiveToggle isActive={isActive} onToggle={toggle} disabled={updateStatus.isPending} />
      </td>
      <td className="px-6 py-4 text-right">
        <Link to={`/admin/trainers/${trainer.id}`}>
          <ChevronRight className="w-4 h-4 text-slate-400" />
        </Link>
      </td>
    </tr>
  )
}

export default function TrainersPage() {
  const { data: trainers, isLoading: trainersLoading } = useAllUsers('TRAINER')
  const { data: admins, isLoading: adminsLoading } = useAllUsers('ADMIN')
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState<'ALL' | 'ADMIN' | 'TRAINER'>('ALL')

  const isLoading = trainersLoading || adminsLoading
  if (isLoading) return <TrainersPageSkeleton />
  const allUsers: AdminUser[] = [...(admins ?? []), ...(trainers ?? [])]

  const filtered = allUsers.filter((u) => {
    const matchesSearch =
      search === '' ||
      u.display_name.toLowerCase().includes(search.toLowerCase()) ||
      u.email.toLowerCase().includes(search.toLowerCase())

    const matchesRole =
      roleFilter === 'ALL' ||
      u.roles.includes(roleFilter)

    return matchesSearch && matchesRole
  })

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Admin &amp; Trainer Access" subtitle="Manage admin and trainer accounts across all institutions" />

      {/* Toolbar */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 mb-4">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 border border-slate-200 rounded-xl text-sm text-gray-900 bg-white placeholder:text-gray-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400"
          />
        </div>

        <CustomSelect
          value={roleFilter}
          onChange={(val) => setRoleFilter(val as 'ALL' | 'ADMIN' | 'TRAINER')}
          options={[
            { value: 'ALL', label: 'All roles' },
            { value: 'ADMIN', label: 'Admin' },
            { value: 'TRAINER', label: 'Trainer' },
          ]}
          className="min-w-[140px]"
        />

        <button
          type="button"
          title="Coming soon"
          disabled
          className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-xl opacity-60 cursor-not-allowed"
        >
          + Invite user
        </button>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
        {!isLoading && (!filtered.length ? (
          <EmptyState
            icon={UserCheck}
            title="No users found"
            description="No admin or trainer accounts match your search."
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
                    Role
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Email
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Active
                  </th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {filtered.map((user) => (
                  <TrainerRow key={user.id} trainer={user} />
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </PageContainer>
  )
}
