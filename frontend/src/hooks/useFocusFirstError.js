import { useEffect } from 'react'

/**
 * When a form is submitted with mistakes, move focus to the first field with an error,
 * so keyboard and screen reader users land on what needs fixing.
 */
export function useFocusFirstError(formRef, errors) {
  const hasErrors = Object.keys(errors).length > 0
  useEffect(() => {
    if (hasErrors) formRef.current?.querySelector('[aria-invalid="true"]')?.focus()
  }, [errors, hasErrors, formRef])
}
