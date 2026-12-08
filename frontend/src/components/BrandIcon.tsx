interface BrandIconProps {
  size?: number;
}

export default function BrandIcon({ size = 18 }: BrandIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {/* Left half of a 5-point star */}
      <path
        d="M11 3L8.2 9.1L2 10L6.6 14.3L5.4 20.8L11 17.6Z"
        fill="currentColor"
        fillOpacity="0.22"
      />
      {/* Rocket launching from the star (top-right) */}
      <path d="M16.5 9.5C19 6 22.5 4.5 24.5 4.5C24.5 6.5 23 10 19.5 12.5L16.5 9.5Z" />
      <path d="M16.5 9.5L14 10.5M19.5 12.5L18.5 15" />
      <circle cx="21" cy="8" r="1" fill="currentColor" stroke="none" />
      {/* Money coin / dollar emerging (middle-right) */}
      <circle cx="22.5" cy="16.5" r="3.2" />
      <path d="M22.5 14.8v3.4M21.4 15.8c0-.5.5-.8 1.1-.8s1.1.3 1.1.8c0 .9-2.2.6-2.2 1.5 0 .5.5.8 1.1.8s1.1-.3 1.1-.8" />
      {/* Present / gift box emerging (bottom-right) */}
      <rect x="13.5" y="19" width="6.5" height="5.5" rx="1" />
      <path d="M13.5 21.2h6.5M16.75 19v5.5" />
      <path d="M16.75 19c-.9-1.2-2.2-1.2-2.2-.2s1.3.8 2.2.2c.9.6 2.2.8 2.2-.2s-1.3-1-2.2.2Z" />
    </svg>
  );
}
