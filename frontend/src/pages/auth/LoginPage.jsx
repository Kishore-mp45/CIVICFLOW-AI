import { CircleAlertIcon, InfoIcon } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { PasswordField } from '@/components/common/PasswordField'
import { TextField } from '@/components/common/TextField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'
import { canOpen, homePathFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import {
  collectErrors,
  pickFieldErrors,
  validateEmail,
  validateLoginPassword,
} from '@/utils/validation'

import { AuthCard } from './AuthCard'

/** Only follow paths inside this app, so a crafted link cannot send users elsewhere. */
function safeInternalPath(path) {
  return typeof path === 'string' && path.startsWith('/') && !path.startsWith('//') ? path : null
}

export default function LoginPage() {
  usePageTitle('Sign in')
  const { login, sessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const formRef = useRef(null)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useFocusFirstError(formRef, errors)

  const notice = location.state?.notice

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)

    const found = collectErrors({
      email: validateEmail(email),
      password: validateLoginPassword(password),
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)
    try {
      const user = await login({ email: email.trim(), password })
      const from = safeInternalPath(location.state?.from)
      navigate(from && canOpen(user.role, from) ? from : homePathFor(user.role), { replace: true })
    } catch (error) {
      const fieldErrors = pickFieldErrors(error, ['email', 'password'])
      setErrors(fieldErrors)
      if (Object.keys(fieldErrors).length === 0) {
        const wrongDetails = error.status === 401 && error.code.startsWith('http_')
        setFormError(wrongDetails ? 'The email or password is not correct.' : error.message)
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthCard
      title="Sign in"
      description="Use the account you registered with CivicFlow AI."
      footer={
        <>
          <p>
            New here?{' '}
            <Link
              to="/register"
              className="font-medium text-primary underline underline-offset-4 hover:text-primary-hover"
            >
              Create a citizen account
            </Link>
          </p>
          <p>
            Have a reset code from an administrator?{' '}
            <Link
              to="/password-reset"
              className="font-medium text-primary underline underline-offset-4 hover:text-primary-hover"
            >
              Set a new password
            </Link>
          </p>
        </>
      }
    >
      <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
        {sessionExpired ? (
          <Alert variant="info" role="status">
            <InfoIcon aria-hidden="true" />
            <AlertDescription>Your session ended. Sign in again to continue.</AlertDescription>
          </Alert>
        ) : null}
        {notice ? (
          <Alert variant="success" role="status">
            <InfoIcon aria-hidden="true" />
            <AlertDescription>{notice}</AlertDescription>
          </Alert>
        ) : null}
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
          autoComplete="username"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email}
        />
        <PasswordField
          label="Password"
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
        />
        <Button type="submit" size="lg" disabled={submitting}>
          {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
          {submitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
    </AuthCard>
  )
}
