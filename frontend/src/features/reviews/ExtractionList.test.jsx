import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ExtractionList } from './ExtractionList'

const file = (id, name) => ({ id, original_name: name, purpose: 'complaint' })

describe('ExtractionList', () => {
  it('shows each kind of file in readable words', () => {
    render(
      <ExtractionList
        files={[file(1, 'road.jpg'), file(2, 'note.mp3'), file(3, 'letter.pdf')]}
        extractions={[
          {
            id: 1,
            file_id: 1,
            kind: 'image_findings',
            content: 'A deep pothole.',
            quality_flags: ['dark'],
            data: { issue_category: 'pothole', hazards: ['open edge'], usage: { attempts: 1 } },
            processor: 'sarvam:test',
          },
          {
            id: 2,
            file_id: 2,
            kind: 'transcript',
            content: 'The drain is blocked.',
            language: 'ta-IN',
            data: { language_probability: 0.91 },
            processor: 'sarvam:test',
          },
        ]}
      />,
    )
    expect(screen.getByText('Image findings: road.jpg')).toBeInTheDocument()
    expect(screen.getByText('Dark photo')).toBeInTheDocument()
    expect(screen.getByText('open edge')).toBeInTheDocument()
    expect(screen.getByText('Tamil')).toBeInTheDocument()
    expect(screen.getByText('91%')).toBeInTheDocument()
    expect(screen.getByText('letter.pdf')).toBeInTheDocument()
    expect(screen.queryByText(/attempts/)).toBeNull()
  })

  it('says so when there are no files', () => {
    render(<ExtractionList files={[]} extractions={[]} />)
    expect(screen.getByText('No files were attached to read.')).toBeInTheDocument()
  })
})
