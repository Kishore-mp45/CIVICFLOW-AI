import { CircleAlertIcon } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import * as authApi from '@/api/auth'
import { PasswordField } from '@/components/common/PasswordField'
import { TextField } from '@/components/common/TextField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import {
  PASSWORD_MIN_LENGTH,
  collectErrors,
  pickFieldErrors,
  validateEmail,
  validateNewPassword,
  validatePasswordConfirmation,
} from '@/utils/validation'

import { AuthCard } from './AuthCard'

export default function RegisterPage() {
  usePageTitle('Create an account')
  const navigate = useNavigate()
  const formRef = useRef(null)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useFocusFirstError(formRef, errors)

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)

    const found = collectErrors({
      email: validateEmail(email),
      password: validateNewPassword(password),
      confirmation: validatePasswordConfirmation(password, confirmation),
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)
    try {
      await authApi.register({ email: email.trim(), password })
      navigate('/login', {
        replace: true,
        state: { notice: 'Your account was created. Sign in to continue.' },
      })
    } catch (error) {
      const fieldErrors = pickFieldErrors(error, ['email', 'password'])
      setErrors(fieldErrors)
      if (Object.keys(fieldErrors).length === 0) setFormError(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthCard
      title="Create a citizen account"
      description="You need an account to report a problem and follow its progress."
      footer={
        <p>
          Already registered?{' '}
          <Link
            to="/login"
            className="font-medium text-primary underline underline-offset-4 hover:text-primary-hover"
          >
            Sign in
          </Link>
        </p>
      }
    >
      <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
        {formError ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <TextField
          label="Email address"
          name="email"
          type="email"
          spellCheck={false}
          inputMode="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email}
        />
        <PasswordField
          label="Password"
          name="password"
          autoComplete="new-password"
          description={`At least ${PASSWORD_MIN_LENGTH} characters.`}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
        />
        <PasswordField
          label="Confirm password"
          name="confirm-password"
          autoComplete="new-password"
          value={confirmation}
          onChange={(event) => setConfirmation(event.target.value)}
          error={errors.confirmation}
        />
        <Button type="submit" size="lg" disabled={submitting}>
          {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
          {submitting ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
    </AuthCard>
  )
}
