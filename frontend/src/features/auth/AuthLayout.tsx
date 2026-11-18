import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { IllustrationBoard } from './IllustrationBoard'

interface AuthLayoutProps {
  children: ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <main className="min-h-screen lg:grid lg:grid-cols-[54%_46%]">
      {/* Left branding panel */}
      <section className="relative flex min-h-[340px] flex-col overflow-hidden bg-[#0e1420] px-7 py-8 text-white sm:px-12 lg:min-h-screen lg:px-14 lg:py-10">
        {/* Dotted background */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-35"
          style={{
            backgroundImage:
              'radial-gradient(#344159 1px, transparent 1px)',
            backgroundSize: '19px 19px',
          }}
        />

        <div className="relative z-10 flex h-full flex-1 flex-col">
          <Link
            to="/login"
            className="flex w-fit items-center gap-2.5 text-sm font-semibold"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-[#5965e9] text-white">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                aria-hidden="true"
                className="h-4 w-4"
              >
                <path
                  d="m5 12 4 4L19 6"
                  stroke="currentColor"
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            Issue Tracker
          </Link>

          <div className="mt-16 max-w-[465px] lg:mt-20">
            <h1 className="text-[38px] leading-[1.12] font-bold tracking-tight sm:text-[44px]">
              Plan it. Track it.
              <br />
              <span className="text-[#7684ff]">
                Ship it.
              </span>
            </h1>

            <p className="mt-5 max-w-[420px] text-[15px] leading-6 text-[#aebfdd]">
              Every bug, task and feature in one focused board
              — so your team always knows what's next.
            </p>

            {/* Illustration added in the next step */}
            <div className="mt-12">
                <IllustrationBoard/>
            </div>
          </div>

          <p className="mt-auto pt-12 text-xs text-[#8092b3]">
             © 2026 Issue Tracker
          </p>
        </div>
      </section>

      {/* Right form panel */}
      <section className="flex min-h-[500px] items-center justify-center bg-white px-6 py-14 sm:px-10 lg:min-h-screen">
        <div className="w-full max-w-[336px]">
          {children}
        </div>
      </section>
    </main>
  )
}
