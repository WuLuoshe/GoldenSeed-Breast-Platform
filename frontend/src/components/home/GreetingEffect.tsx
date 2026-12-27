import { Flower, Heart, Sparkle } from '@phosphor-icons/react'

export default function GreetingEffect({ variant }: { variant: number }) {
  return <span className={`home-greeting-effect greeting-${variant}`} aria-hidden="true">
    <span className="greeting-ring" />
    {[0, 1, 2, 3].map(i => <span className={`greeting-mote mote-${i}`} key={i}>
      {variant === 7 ? <Flower weight="duotone" /> : variant === 2 || variant === 5 ? <Heart weight="fill" /> : <Sparkle weight="fill" />}
    </span>)}
  </span>
}
