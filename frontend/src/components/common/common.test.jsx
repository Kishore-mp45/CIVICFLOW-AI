import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { COMPLAINT_STATUSES } from '@/utils/status'
import { pageWindow } from '@/utils/pagination'

import { ConfirmDialog } from './ConfirmDialog'
import { DataTable } from './DataTable'
import { PaginationBar } from './PaginationBar'
import { PasswordField } from './PasswordField'
import { SelectField } from './SelectField'
import { StatusBadge } from './StatusBadge'
import { TextField } from './TextField'
import { EmptyState, ErrorState, LoadingState } from './states'

describe('StatusBadge', () => {
  it.each(Object.entries(COMPLAINT_STATUSES))(
    'shows words for %s, not only colour',
    (code, { label }) => {
      render(<StatusBadge status={code} />)
      expect(screen.getByText(label)).toBeInTheDocument()
    },
  )

  it('shows an unknown status as received', () => {
    render(<StatusBadge status="SOMETHING_NEW" />)
    expect(screen.getByText('SOMETHING_NEW')).toBeInTheDocument()
  })
})

describe('states', () => {
  it('announces loading with visible text', () => {
    render(<LoadingState label="Loading complaints" />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading complaints')
  })

  it('explains an empty list and offers the next step', () => {
    render(
      <EmptyState
        title="No complaints yet"
        description="Report your first problem."
        action={<button>Report</button>}
      />,
    )
    expect(screen.getByText('No complaints yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Report' })).toBeInTheDocument()
  })

  it('shows an error with its reference and retries on request', async () => {
    const onRetry = vi.fn()
    render(
      <ErrorState
        error={{ message: 'The server is busy.', requestId: 'req-9' }}
        onRetry={onRetry}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('The server is busy.')
    expect(screen.getByText(/req-9/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /try again/i }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('has no retry button when there is nothing to retry', () => {
    render(<ErrorState error={{ message: 'Not allowed.' }} />)
    expect(screen.queryByRole('button')).toBeNull()
  })
})

describe('TextField', () => {
  it('links the label, helper text and error to the input', () => {
    render(
      <TextField
        label="Email address"
        description="We never share it."
        error="Enter a valid email."
      />,
    )
    const input = screen.getByLabelText('Email address')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    const described = input.getAttribute('aria-describedby').split(' ')
    expect(described).toHaveLength(2)
    expect(document.getElementById(described[1])).toHaveTextContent('Enter a valid email.')
  })

  it('is not marked invalid without an error', () => {
    render(<TextField label="Name" />)
    expect(screen.getByLabelText('Name')).not.toHaveAttribute('aria-invalid')
  })
})

describe('PasswordField', () => {
  it('hides the password until asked to show it', async () => {
    render(<PasswordField label="Password" />)
    const input = screen.getByLabelText('Password')
    expect(input).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(input).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Hide password' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })
})

describe('SelectField', () => {
  it('can be operated with the keyboard', async () => {
    const onChange = vi.fn()
    render(
      <SelectField
        label="Category"
        options={[
          { value: 'pothole', label: 'Pothole' },
          { value: 'garbage', label: 'Garbage' },
        ]}
        onValueChange={onChange}
      />,
    )
    const trigger = screen.getByRole('combobox', { name: 'Category' })
    trigger.focus()
    await userEvent.keyboard('{Enter}')
    await userEvent.click(await screen.findByRole('option', { name: 'Garbage' }))
    expect(onChange).toHaveBeenCalledWith('garbage')
  })
})

describe('DataTable', () => {
  const columns = [
    { key: 'ref', header: 'Reference' },
    { key: 'status', header: 'Status', cell: (row) => <StatusBadge status={row.status} /> },
  ]
  const rows = [
    { id: 1, ref: 'CF-0001', status: 'ASSIGNED' },
    { id: 2, ref: 'CF-0002', status: 'RESOLVED' },
  ]

  it('shows rows with column headers and a caption for screen readers', () => {
    render(<DataTable caption="Complaints" columns={columns} rows={rows} getRowId={(r) => r.id} />)
    expect(screen.getByRole('table', { name: 'Complaints' })).toBeInTheDocument()
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent)).toEqual([
      'Reference',
      'Status',
    ])
    expect(screen.getByText('CF-0002')).toBeInTheDocument()
    expect(screen.getByText('Resolved')).toBeInTheDocument()
  })

  it('shows placeholders while loading', () => {
    render(
      <DataTable caption="Complaints" columns={columns} rows={[]} getRowId={(r) => r.id} loading />,
    )
    expect(screen.getByRole('table')).toHaveAttribute('aria-busy', 'true')
  })

  it('shows an empty state when there are no rows', () => {
    render(
      <DataTable
        caption="Complaints"
        columns={columns}
        rows={[]}
        getRowId={(r) => r.id}
        emptyTitle="No complaints"
      />,
    )
    expect(screen.queryByRole('table')).toBeNull()
    expect(screen.getByText('No complaints')).toBeInTheDocument()
  })
})

describe('pageWindow', () => {
  it('shows neighbours with gaps for long lists', () => {
    expect(pageWindow(5, 10).map((i) => (i.type === 'gap' ? '…' : i.number))).toEqual([
      1,
      '…',
      4,
      5,
      6,
      '…',
      10,
    ])
  })

  it('shows every page of a short list', () => {
    expect(pageWindow(1, 3).map((i) => i.number)).toEqual([1, 2, 3])
  })
})

describe('PaginationBar', () => {
  it('is hidden when there is one page', () => {
    const { container } = render(<PaginationBar page={1} pageCount={1} onPageChange={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('changes page with the mouse and marks the current page', async () => {
    const onPageChange = vi.fn()
    render(<PaginationBar page={2} pageCount={5} onPageChange={onPageChange} />)
    expect(screen.getByRole('link', { name: 'Page 2' })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(screen.getByRole('link', { name: 'Page 3' }))
    expect(onPageChange).toHaveBeenCalledWith(3)
    await userEvent.click(screen.getByRole('link', { name: /previous/i }))
    expect(onPageChange).toHaveBeenCalledWith(1)
  })

  it('can be used with the keyboard', async () => {
    const onPageChange = vi.fn()
    render(<PaginationBar page={1} pageCount={3} onPageChange={onPageChange} />)
    screen.getByRole('link', { name: 'Page 2' }).focus()
    await userEvent.keyboard('{Enter}')
    expect(onPageChange).toHaveBeenCalledWith(2)
  })

  it('does not go before the first page', async () => {
    const onPageChange = vi.fn()
    render(<PaginationBar page={1} pageCount={3} onPageChange={onPageChange} />)
    expect(screen.getByRole('link', { name: /previous/i })).toHaveAttribute('aria-disabled', 'true')
  })
})

describe('ConfirmDialog', () => {
  function Harness({ onConfirm }) {
    const [open, setOpen] = useState(true)
    return (
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Reject this complaint?"
        description="The citizen will be told it was rejected."
        confirmLabel="Reject"
        destructive
        onConfirm={onConfirm}
      />
    )
  }

  it('has a title, description and labelled buttons', () => {
    render(<Harness onConfirm={() => {}} />)
    const dialog = screen.getByRole('dialog', { name: 'Reject this complaint?' })
    expect(dialog).toHaveAccessibleDescription('The citizen will be told it was rejected.')
    expect(within(dialog).getByRole('button', { name: 'Reject' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  })

  it('confirms with the button', async () => {
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it('closes with Escape without confirming', async () => {
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(onConfirm).not.toHaveBeenCalled()
  })

  it('closes with Cancel', async () => {
    render(<Harness onConfirm={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('cannot be dismissed or repeated while the action is running', async () => {
    const onOpenChange = vi.fn()
    render(
      <ConfirmDialog
        open
        onOpenChange={onOpenChange}
        title="Working"
        confirmLabel="Confirm"
        pending
        onConfirm={() => {}}
      />,
    )
    expect(screen.getByRole('button', { name: /confirm/i })).toBeDisabled()
    await userEvent.keyboard('{Escape}')
    expect(onOpenChange).not.toHaveBeenCalled()
  })
})

describe('dialog focus', () => {
  // Most dialogs open from state, with no trigger, so the dialog itself must remember who
  // opened it. Without that, focus fell to the top of the page on close.
  function Opener({ removeOpenerOnConfirm = false }) {
    const [open, setOpen] = useState(false)
    const [gone, setGone] = useState(false)
    return (
      <main id="main-content" tabIndex={-1}>
        {gone ? null : (
          <button type="button" onClick={() => setOpen(true)}>
            Deactivate user
          </button>
        )}
        <ConfirmDialog
          open={open}
          onOpenChange={setOpen}
          title="Deactivate this user?"
          confirmLabel="Deactivate"
          onConfirm={() => {
            if (removeOpenerOnConfirm) setGone(true)
            setOpen(false)
          }}
        />
      </main>
    )
  }

  it('returns focus to the control that opened it, after Escape or Cancel', async () => {
    render(<Opener />)
    const opener = screen.getByRole('button', { name: 'Deactivate user' })

    await userEvent.click(opener)
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(opener).toHaveFocus()

    await userEvent.click(opener)
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(opener).toHaveFocus()
  })

  it('returns focus to a button that disabled itself while it worked', async () => {
    // Like "Reset code": the button is disabled while the code is issued, so the browser
    // takes focus away from it before the dialog opens.
    function BusyOpener() {
      const [open, setOpen] = useState(false)
      const [busy, setBusy] = useState(false)
      return (
        <main id="main-content" tabIndex={-1}>
          <button
            type="button"
            disabled={busy}
            onClick={async (event) => {
              setBusy(true)
              event.currentTarget.blur()
              await Promise.resolve()
              setOpen(true)
              setBusy(false)
            }}
          >
            Reset code
          </button>
          <ConfirmDialog
            open={open}
            onOpenChange={setOpen}
            title="Code issued"
            onConfirm={() => {}}
          />
        </main>
      )
    }
    render(<BusyOpener />)
    const opener = screen.getByRole('button', { name: 'Reset code' })
    await userEvent.click(opener)
    await screen.findByRole('dialog')
    await userEvent.keyboard('{Escape}')
    expect(opener).toHaveFocus()
  })

  it('goes to the main content when the opener has gone', async () => {
    render(<Opener removeOpenerOnConfirm />)
    await userEvent.click(screen.getByRole('button', { name: 'Deactivate user' }))
    await userEvent.click(screen.getByRole('button', { name: 'Deactivate' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(document.getElementById('main-content')).toHaveFocus()
  })
})

describe('DataTable wrapping', () => {
  it('lets cell text wrap so columns can shrink instead of being cut off', () => {
    render(
      <DataTable
        caption="Complaints"
        columns={[{ key: 'text', header: 'Problem' }]}
        rows={[{ id: 1, text: 'A long description' }]}
        getRowId={(row) => row.id}
      />,
    )
    expect(screen.getByRole('cell', { name: 'A long description' })).toHaveClass(
      'whitespace-normal',
    )
  })
})
