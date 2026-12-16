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
  validateNewPassword,
  validatePasswordConfirmation,
  validateRequired,
} from '@/utils/validation'

import { AuthCard } from './AuthCard'

/**
 * Password recovery with a single-use code that an Admin issues and passes on outside the
 * system. Email and SMS delivery are future work (conflict C-03 in the implementation plan).
 */
export default function PasswordResetPage() {
  usePageTitle('Set a new password')
  const navigate = useNavigate()
  const formRef = useRef(null)

  const [code, setCode] = useState('')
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
      code: validateRequired(code, 'Enter the reset code you were given.'),
      password: validateNewPassword(password),
      confirmation: validatePasswordConfirmation(password, confirmation),
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)
    try {
      await authApi.resetPassword({ code: code.trim(), newPassword: password })
      navigate('/login', {
        replace: true,
        state: { notice: 'Your password was changed. Sign in with the new password.' },
      })
    } catch (error) {
      // The server's field name for the new password is "new_password".
      const fieldErrors = pickFieldErrors(error, ['code', 'new_password'])
      if (fieldErrors.new_password) {
        fieldErrors.password = fieldErrors.new_password
        delete fieldErrors.new_password
      }
      setErrors(fieldErrors)
      if (Object.keys(fieldErrors).length === 0) setFormError(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthCard
      title="Set a new password"
      description="Enter the single-use reset code an administrator gave you, then choose a new password."
      footer={
        <p>
          <Link
            to="/login"
            className="font-medium text-primary underline underline-offset-4 hover:text-primary-hover"
          >
            Back to sign in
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
          label="Reset code"
          name="reset-code"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          error={errors.code}
        />
        <PasswordField
          label="New password"
          name="new-password"
          autoComplete="new-password"
          description={`At least ${PASSWORD_MIN_LENGTH} characters.`}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
        />
        <PasswordField
          label="Confirm new password"
          name="confirm-new-password"
          autoComplete="new-password"
          value={confirmation}
          onChange={(event) => setConfirmation(event.target.value)}
          error={errors.confirmation}
        />
        <Button type="submit" size="lg" disabled={submitting}>
          {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
          {submitting ? 'Saving…' : 'Save new password'}
        </Button>
      </form>
    </AuthCard>
  )
}
