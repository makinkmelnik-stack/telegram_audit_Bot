import { useEffect, useState } from 'react'
import { fetchStats } from '../api/client'

function StatCard({ icon, label, value, sub, color = 'blue' }) {
  const colors = {
    blue:   'bg-blue-50 text-blue-700',
    green:  'bg-green-50 text-green-700',
    purple: 'bg-purple-50 text-purple-700',
    orange: 'bg-orange-50 text-orange-700',
  }
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <div className={`inline-flex items-center justify-center w-10 h-10 rounded-lg text-lg ${colors[color]}`}>
        {icon}
      </div>
      <div className="mt-3">
        <div className="text-2xl font-bold text-gray-900">{value ?? '…'}</div>
        <div className="text-sm font-medium text-gray-600 mt-0.5">{label}</div>
        {sub && <div className="text-xs text-gray-400 mt-1">{sub}</div>}
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState(null)
  const [err, setErr]     = useState('')

  useEffect(() => {
    fetchStats()
      .then(setStats)
      .catch(() => setErr('Не удалось загрузить статистику'))
  }, [])

  if (err) return <p className="text-red-600">{err}</p>

  const fmt = (n) => (n === undefined ? '…' : n?.toLocaleString('ru-RU'))

  return (
    <div>
      <h1 className="text-xl font-bold text-gray-900 mb-6">Дашборд</h1>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon="👤"
          label="Пользователей"
          value={fmt(stats?.total_users)}
          sub={`+${fmt(stats?.new_users_today)} сегодня`}
          color="blue"
        />
        <StatCard
          icon="🏪"
          label="Магазинов"
          value={fmt(stats?.total_stores)}
          sub={`${fmt(stats?.active_stores)} активных`}
          color="green"
        />
        <StatCard
          icon="🔍"
          label="Аудитов"
          value={fmt(stats?.total_audits)}
          sub={`${fmt(stats?.audits_today)} сегодня`}
          color="purple"
        />
        <StatCard
          icon="💳"
          label="Подписок"
          value={fmt(stats?.active_subscriptions)}
          sub={stats ? `${(stats.total_revenue_rub || 0).toLocaleString('ru-RU')} ₽ активных` : ''}
          color="orange"
        />
      </div>

      <div className="mt-6 bg-white rounded-xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-2">Быстрые ссылки</h2>
        <div className="flex gap-3 flex-wrap">
          {[
            { href: '/users',         label: '👤 Пользователи' },
            { href: '/stores',        label: '🏪 Магазины' },
            { href: '/audits',        label: '🔍 Аудиты' },
            { href: '/subscriptions', label: '💳 Подписки' },
          ].map(({ href, label }) => (
            <a
              key={href}
              href={href}
              className="px-4 py-2 text-sm bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors font-medium"
            >
              {label}
            </a>
          ))}
        </div>
      </div>
    </div>
  )
}
