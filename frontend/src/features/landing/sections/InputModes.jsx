import { AudioLinesIcon, CameraIcon, FileTextIcon, MessageSquareTextIcon } from 'lucide-react'

import { Reveal } from '@/components/motion/Reveal'

import { INPUT_MODES } from '../content'
import { SectionHeading } from '../parts/SectionHeading'

const ICONS = {
  text: MessageSquareTextIcon,
  photo: CameraIcon,
  voice: AudioLinesIcon,
  document: FileTextIcon,
}

/** The four ways a citizen can report a problem, as one quiet row rather than a wall of cards. */
export function InputModes() {
  return (
    <section aria-labelledby="inputs-title" className="cf-section cf-inputs">
      <div className="cf-container">
        <Reveal>
          <SectionHeading
            id="inputs-title"
            eyebrow={INPUT_MODES.eyebrow}
            title={INPUT_MODES.title}
          />
        </Reveal>
        <ul className="cf-inputs__list">
          {INPUT_MODES.items.map((item, index) => {
            const Icon = ICONS[item.icon]
            return (
              <Reveal as="li" key={item.title} delay={index * 80} className="cf-inputs__item">
                <span className="cf-inputs__icon">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <h3 className="cf-h3">{item.title}</h3>
                <p className="cf-inputs__text">{item.text}</p>
              </Reveal>
            )
          })}
        </ul>
      </div>
    </section>
  )
}
