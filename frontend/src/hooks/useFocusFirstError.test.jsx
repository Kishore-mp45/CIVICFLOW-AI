import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef, useState } from 'react'
import { describe, expect, it } from 'vitest'

import { useFocusFirstError } from './useFocusFirstError'

/**
 * A form like the real ones: sending checks both fields, typing in a field clears its
 * error. `serverErrors`, when given, arrive after the send, as a server answer would.
 */
function TwoFieldForm({ serverErrors }) {
  const formRef = useRef(null)
  const [values, setValues] = useState({ email: '', department: '' })
  const [errors, setErrors] = useState({})
  useFocusFirstError(formRef, errors)

  function handleSubmit(event) {
    event.preventDefault()
    if (serverErrors) {
      setErrors({})
      Promise.resolve().then(() => setErrors(serverErrors))
      return
    }
    const found = {}
    if (!values.email) found.email = 'Enter an email.'
    if (!values.department) found.department = 'Enter a department.'
    setErrors(found)
  }

  const field = (name) => (
    <input
      aria-label={name}
      value={values[name]}
      aria-invalid={errors[name] ? true : undefined}
      onChange={(event) => {
        setValues((current) => ({ ...current, [name]: event.target.value }))
        setErrors((current) => ({ ...current, [name]: undefined }))
      }}
    />
  )

  return (
    <>
      <form ref={formRef} onSubmit={handleSubmit} noValidate>
        {field('email')}
        {field('department')}
        <button type="submit">Send</button>
      </form>
      <input aria-label="search elsewhere" />
    </>
  )
}

describe('useFocusFirstError', () => {
  it('moves focus to the first field with an error when the form is sent', async () => {
    render(<TwoFieldForm />)
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(screen.getByLabelText('email')).toHaveFocus()
  })

  it('leaves focus in the field being fixed while another error remains', async () => {
    render(<TwoFieldForm />)
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await userEvent.keyboard('name@example.com')

    expect(screen.getByLabelText('email')).toHaveFocus()
    expect(screen.getByLabelText('email')).toHaveValue('name@example.com')
    expect(screen.getByLabelText('department')).toHaveAttribute('aria-invalid', 'true')
  })

  it('moves focus to the remaining error when the form is sent again', async () => {
    render(<TwoFieldForm />)
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await userEvent.keyboard('name@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(screen.getByLabelText('department')).toHaveFocus()
  })

  it('moves focus to errors the server reports after the send', async () => {
    render(<TwoFieldForm serverErrors={{ department: 'No such department.' }} />)
    await userEvent.type(screen.getByLabelText('email'), 'name@example.com')
    await userEvent.type(screen.getByLabelText('department'), 'Parks')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(screen.getByLabelText('department')).toHaveFocus())
    expect(screen.getByLabelText('department')).toHaveAttribute('aria-invalid', 'true')
  })

  it('does not react to typing outside the form', async () => {
    render(<TwoFieldForm />)
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await userEvent.type(screen.getByLabelText('search elsewhere'), 'x')
    expect(screen.getByLabelText('search elsewhere')).toHaveFocus()
  })
})
