import { useState } from 'react'
import { TrendingUp, CreditCard, Wallet, Building2 } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { EmptyState } from '../../components/ui/EmptyState'
import { useCreditUsage, useInstitutions } from '../../hooks/useAdmin'
import { CustomSelect } from '../../components/ui/CustomSelect'
import { Skeleton, SkeletonHero } from '../../components/ui/Skeleton'

function AnalyticsSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="animate-pulse flex items-center gap-3 mb-6">
        <Skeleton className="h-4 w-20" />
        <Skeleton className="h-9 w-56 rounded-lg" />
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="bg-white dark:bg-gray-800 rounded-2xl p-5">
            <Skeleton className="h-3 w-24 mb-3" />
            <Skeleton className="h-6 w-16" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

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

export default function AnalyticsPage() {
  const [selectedInstitutionId, setSelectedInstitutionId] = useState<string>('')
  const { data: institutions, isLoading: instLoading } = useInstitutions()
  const { data: usage, isLoading: usageLoading } = useCreditUsage(selectedInstitutionId || undefined)

  const noSelection = !selectedInstitutionId
  const statCards = [
    {
      label: 'Credits Granted',
      value: noSelection ? '—' : (usage?.total_credits_granted ?? 0),
      icon: CreditCard,
      color: 'bg-green-50',
      iconColor: 'text-green-600',
      textColor: 'text-green-700',
    },
    {
      label: 'Credits Debited',
      value: noSelection ? '—' : (usage?.total_credits_debited ?? 0),
      icon: TrendingUp,
      color: 'bg-blue-50',
      iconColor: 'text-blue-600',
      textColor: 'text-blue-700',
    },
    {
      label: 'Credits Refunded',
      value: noSelection ? '—' : (usage?.total_credits_refunded ?? 0),
      icon: TrendingUp,
      color: 'bg-amber-50',
      iconColor: 'text-amber-600',
      textColor: 'text-amber-700',
    },
    {
      label: 'Active Wallets',
      value: noSelection ? '—' : (usage?.active_wallets ?? 0),
      icon: Wallet,
      color: 'bg-purple-50',
      iconColor: 'text-purple-600',
      textColor: 'text-purple-700',
    },
  ]

  if (instLoading) return <AnalyticsSkeleton />

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Analytics" subtitle="Credit usage and wallet metrics per institution" />

      {/* Institution selector for credit usage */}
      <div className="flex items-center gap-3 mb-6">
        <span className="text-sm font-medium text-slate-600 shrink-0">Institution</span>
        <CustomSelect
          value={selectedInstitutionId}
          onChange={(val) => setSelectedInstitutionId(val)}
          options={[
            { value: '', label: '— select institution —' },
            ...(institutions?.map((inst) => ({ value: inst.id, label: inst.name })) ?? []),
          ]}
          className="min-w-[220px]"
        />
      </div>

      {/* Credit usage stat cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
        {statCards.map((card) => (
          <div key={card.label} className="bg-white rounded-2xl shadow-sm border border-slate-100 p-5">
            <div className="flex items-center gap-3 mb-2">
              <span className={`p-2 rounded-xl ${card.color}`}>
                <card.icon className={`w-4 h-4 ${card.iconColor}`} />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
                {card.label}
              </p>
            </div>
            {!usageLoading && (
              <p className={`text-3xl font-bold ${card.textColor}`}>{card.value}</p>
            )}
          </div>
        ))}
      </div>

      {/* Credit utilisation summary */}
      {!usageLoading && usage && (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-8">
          <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Credit Utilisation</h2>
          <div className="space-y-3">
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm text-slate-600">Debit rate</span>
                <span className="text-sm font-semibold text-slate-900 dark:text-gray-100">
                  {usage.total_credits_granted > 0
                    ? Math.round((usage.total_credits_debited / usage.total_credits_granted) * 100)
                    : 0}
                  %
                </span>
              </div>
              <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className="h-2 bg-blue-500 rounded-full"
                  style={{
                    width: `${
                      usage.total_credits_granted > 0
                        ? Math.min(
                            100,
                            Math.round(
                              (usage.total_credits_debited / usage.total_credits_granted) * 100
                            )
                          )
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm text-slate-600">Refund rate</span>
                <span className="text-sm font-semibold text-slate-900 dark:text-gray-100">
                  {usage.total_credits_debited > 0
                    ? Math.round((usage.total_credits_refunded / usage.total_credits_debited) * 100)
                    : 0}
                  %
                </span>
              </div>
              <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className="h-2 bg-amber-500 rounded-full"
                  style={{
                    width: `${
                      usage.total_credits_debited > 0
                        ? Math.min(
                            100,
                            Math.round(
                              (usage.total_credits_refunded / usage.total_credits_debited) * 100
                            )
                          )
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Institution table */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
        <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Institutions Overview</h2>
        {!instLoading && (!institutions?.length ? (
          <EmptyState
            icon={Building2}
            title="No institutions"
            description="No institutions have been created yet."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="text-left pb-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Institution
                  </th>
                  <th className="text-left pb-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Type
                  </th>
                  <th className="text-left pb-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="text-left pb-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Created
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {institutions.map((inst) => (
                  <tr key={inst.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                    <td className="py-3">
                      <p className="font-medium text-slate-900 dark:text-gray-100">{inst.name}</p>
                      <p className="text-xs font-mono text-slate-400">{inst.slug}</p>
                    </td>
                    <td className="py-3 text-slate-600">{inst.institution_type ?? '—'}</td>
                    <td className="py-3">
                      <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${statusChip(inst.institution_status)}`}>
                        {inst.institution_status}
                      </span>
                    </td>
                    <td className="py-3 text-slate-500">{formatDate(inst.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </PageContainer>
  )
}
