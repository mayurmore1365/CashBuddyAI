import { createContext, useContext, useMemo, useState } from 'react'

const PeriodContext = createContext()

function formatISODate(year, month, day) {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

export function buildMonthOptions(count = 12) {
  const now = new Date()
  const opts = []
  for (let i = 0; i < count; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1)
    const year = d.getFullYear()
    const month = d.getMonth() + 1
    const lastDay = new Date(year, month, 0).getDate()
    opts.push({
      value: `${year}-${String(month).padStart(2, '0')}`,
      label: d.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }),
      year,
      month,
      dateFrom: formatISODate(year, month, 1),
      dateTo: formatISODate(year, month, lastDay),
    })
  }
  return opts
}

export function PeriodProvider({ children }) {
  const monthOptions = useMemo(() => buildMonthOptions(12), [])
  const currentPeriodValue = monthOptions[0].value
  const [selectedPeriod, setSelectedPeriod] = useState(currentPeriodValue)

  const selectedOption =
    monthOptions.find((o) => o.value === selectedPeriod) || monthOptions[0]
  const isCurrentMonth = selectedOption.value === currentPeriodValue

  return (
    <PeriodContext.Provider
      value={{
        monthOptions,
        selectedPeriod: selectedOption.value,
        setSelectedPeriod,
        selectedOption,
        isCurrentMonth,
      }}
    >
      {children}
    </PeriodContext.Provider>
  )
}

export function usePeriod() {
  return useContext(PeriodContext)
}
