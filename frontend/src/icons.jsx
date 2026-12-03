import { useId } from 'react'

const base = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
}

const Svg = ({ children, ...props }) => (
  <svg {...base} {...props}>
    {children}
  </svg>
)

export const SendIcon = (p) => <Svg {...p}><><path d="M22 2 11 13" /><path d="M22 2 15 22l-4-9-9-4z" /></></Svg>
export const StopIcon = (p) => <Svg {...p}><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none" /></Svg>
export const PlusIcon = (p) => <Svg {...p}><><path d="M12 5v14" /><path d="M5 12h14" /></></Svg>
export const TrashIcon = (p) => <Svg {...p}><><path d="M3 6h18" /><path d="M8 6V4h8v2" /><path d="M19 6l-1 14H6L5 6" /></></Svg>
export const MenuIcon = (p) => <Svg {...p}><><path d="M3 6h18" /><path d="M3 12h18" /><path d="M3 18h18" /></></Svg>
export const CloseIcon = (p) => <Svg {...p}><><path d="M18 6 6 18" /><path d="m6 6 12 12" /></></Svg>
export const SunIcon = (p) => <Svg {...p}><><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></></Svg>
export const MoonIcon = (p) => <Svg {...p}><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></Svg>
export const CopyIcon = (p) => <Svg {...p}><><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></></Svg>
export const CheckIcon = (p) => <Svg {...p}><path d="M20 6 9 17l-5-5" /></Svg>
export const RetryIcon = (p) => <Svg {...p}><><path d="M3 12a9 9 0 0 1 15.5-6.3L21 8" /><path d="M21 3v5h-5" /><path d="M21 12a9 9 0 0 1-15.5 6.3L3 16" /><path d="M3 21v-5h5" /></></Svg>
export const ThumbUpIcon = (p) => <Svg {...p}><><path d="M7 10v12" /><path d="M15 5.9 14 10h5.8a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 18.4 22H7V10l4.3-8.4A2.6 2.6 0 0 1 15 5.9z" /></></Svg>
export const ThumbDownIcon = (p) => <Svg {...p}><><path d="M17 14V2" /><path d="M9 18.1 10 14H4.2a2 2 0 0 1-2-2.3l1.4-8A2 2 0 0 1 5.6 2H17v12l-4.3 8.4A2.6 2.6 0 0 1 9 18.1z" /></></Svg>
export const ShieldIcon = (p) => <Svg {...p}><><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="m9 12 2 2 4-4" /></></Svg>
export const AlertIcon = (p) => <Svg {...p}><><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /><path d="M12 9v4" /><path d="M12 17h.01" /></></Svg>
export const SearchIcon = (p) => <Svg {...p}><><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></></Svg>
export const ClockIcon = (p) => <Svg {...p}><><circle cx="12" cy="12" r="10" /><path d="M12 6v6l4 2" /></></Svg>
export const BookIcon = (p) => <Svg {...p}><><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V2H6.5A2.5 2.5 0 0 0 4 4.5z" /><path d="M4 19.5V22h16v-5" /></></Svg>
export const ChevronIcon = (p) => <Svg {...p}><path d="m6 9 6 6 6-6" /></Svg>
export const PhoneIcon = (p) => <Svg {...p}><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.5c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z" /></Svg>

export function Logo({ size = 36 }) {
  const id = useId()
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#06d6a0" />
          <stop offset="1" stopColor="#118ab2" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill={`url(#${id})`} />
      <path d="M17 10h6v7h7v6h-7v7h-6v-7h-7v-6h7z" fill="#fff" />
    </svg>
  )
}
