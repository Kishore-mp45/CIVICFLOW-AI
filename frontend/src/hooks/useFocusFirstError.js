import { useEffect, useRef } from 'react'

/**
 * When a form is sent with mistakes, move focus to the first field with an error,
 * so keyboard and screen reader users land on what needs fixing.
 *
 * Only sending the form moves focus. Errors also change while the person types (each fix
 * clears one), and moving focus then would pull them out of the field they are typing in.
 * So the form's own "submit" sets a flag, typing in the form clears it, and focus moves
 * only while the flag is set. The flag stays set until a field is marked invalid, so
 * mistakes the server reports after the request also get focus.
 */
export function useFocusFirstError(formRef, errors) {
  const justSent = useRef(false)

  useEffect(() => {
    // Listening on the document also covers a form that appears after the page first renders.
    const onSubmit = (event) => {
      if (event.target === formRef.current) justSent.current = true
    }
    const onInput = (event) => {
      if (formRef.current?.contains(event.target)) justSent.current = false
    }
    document.addEventListener('submit', onSubmit, true)
    document.addEventListener('input', onInput, true)
    return () => {
      document.removeEventListener('submit', onSubmit, true)
      document.removeEventListener('input', onInput, true)
    }
  }, [formRef])

  useEffect(() => {
    if (!justSent.current) return
    const first = formRef.current?.querySelector('[aria-invalid="true"]')
    if (!first) return // no field errors yet: the server may still answer with some
    justSent.current = false
    first.focus()
  }, [errors, formRef])
}
