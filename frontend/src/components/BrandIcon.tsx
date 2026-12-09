interface BrandIconProps {
  size?: number;
}

export default function BrandIcon({ size = 18 }: BrandIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {/* Large 4-point star turned 60 degrees on its axis */}
      <g transform="rotate(60 11 22)">
        <path
          d="M11 12.5C12.2 18.2 14.3 20.3 20 21.5C14.3 22.7 12.2 24.8 11 30.5C9.8 24.8 7.7 22.7 2 21.5C7.7 20.3 9.8 18.2 11 12.5Z"
          fill="currentColor"
          fillOpacity="0.24"
        />
      </g>

      {/* Bold Money ($) rising on curved trail (left) */}
      <path d="M7.5 16.5C7.8 13.8 8.3 12 8.7 10.6" strokeWidth="1.35" />
      <path d="M8.5 4.2V10.2" strokeWidth="1.45" />
      <path
        d="M10.2 5.6C10.2 4.8 9.4 4.4 8.5 4.4C7.5 4.4 6.8 4.9 6.8 5.6C6.8 6.9 10.3 6.5 10.3 7.9C10.3 8.7 9.5 9.2 8.5 9.2C7.5 9.2 6.7 8.7 6.7 7.9"
        strokeWidth="1.45"
      />

      {/* Launch guide lines flanking the rocket */}
      <path d="M11.6 11.2L13.4 4.8" strokeWidth="1.3" opacity="0.75" />
      <path d="M19.8 12.2L22.2 6" strokeWidth="1.3" opacity="0.75" />

      {/* Bold Rocket launching upward (center) */}
      <g transform="rotate(10 17 9)">
        <path
          d="M17 2.5L19.4 6C20.1 7.8 20.1 10.4 19.3 12.2H14.7C13.9 10.4 13.9 7.8 14.6 6L17 2.5Z"
          fill="currentColor"
          fillOpacity="0.18"
        />
        <path d="M15.1 5.8H18.9" strokeWidth="1.3" />
        {/* Side fins */}
        <path d="M14.4 10.3L12.3 12.6L14.5 12" />
        <path d="M19.6 10.3L21.7 12.6L19.5 12" />
        {/* Exhaust flames & launch trails */}
        <path d="M15.2 13.6L14.5 18.8" strokeWidth="1.35" />
        <path d="M17 13.6L16.7 19.6" strokeWidth="1.35" />
        <path d="M18.8 13.6L18.9 18.8" strokeWidth="1.35" />
      </g>

      {/* Bold Present / Gift box with bow & curved trails (right) */}
      <path d="M19.5 23.5C21.2 21.4 22.8 20.3 24.4 19.6" strokeWidth="1.3" opacity="0.8" />
      <path d="M21 25.4C22.7 23.4 24.3 22.2 25.8 21.5" strokeWidth="1.3" opacity="0.8" />
      <g transform="rotate(32 26 17.5)">
        <rect
          x="22.5"
          y="14.2"
          width="7"
          height="6.2"
          rx="1"
          fill="currentColor"
          fillOpacity="0.18"
        />
        <path d="M22.5 16.6H29.5M26 14.2V20.4" strokeWidth="1.4" />
        <path d="M26 14.2C24.9 12.8 23.4 12.9 23.4 13.9C23.4 14.8 24.9 14.9 26 14.2C27.1 14.9 28.6 14.8 28.6 13.9C28.6 12.9 27.1 12.8 26 14.2Z" />
      </g>
    </svg>
  );
}
