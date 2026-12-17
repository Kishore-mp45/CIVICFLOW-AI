import { SelectField } from '@/components/common/SelectField'

const FACTORS = {
  duration: ['How long it has lasted', 'Low: up to two days. High: weeks or more.'],
  people_affected: ['How many people are affected', 'Low: one household. High: a neighbourhood.'],
  location_sensitivity: [
    'Sensitive place nearby',
    'High: school, college or hospital close by. Medium: bus stop or market.',
  ],
}

const OPTIONS = [
  { value: 'unknown', label: 'Not known' },
  { value: 'none', label: 'None' },
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]

/** One dropdown for each factor that is still unknown. */
export function FactorFields({ names, values, onChange }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {names.map((name) => {
        const [label, description] = FACTORS[name] ?? [name.replaceAll('_', ' '), undefined]
        return (
          <SelectField
            key={name}
            label={label}
            description={description}
            options={OPTIONS}
            value={values[name] ?? 'unknown'}
            onValueChange={(value) => onChange({ ...values, [name]: value })}
          />
        )
      })}
    </div>
  )
}
