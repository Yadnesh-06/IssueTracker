
const columns = [
  {
    title: 'To do',
    count: 3,
    color: '#94a3b8',
    cards: [
      { id: 1, color: '#14b8a6', width: '75%' },
      { id: 2, color: '#6366f1', width: '60%' },
      { id: 3, color: '#f97316', width: '80%' },
    ],
  },
  {
    title: 'In progress',
    count: 2,
    color: '#fbbf24',
    cards: [
      { id: 1, color: '#f97316', width: '75%' },
    ],
  },
  {
    title: 'Done',
    count: 1,
    color: '#22c55e',
    cards: [
      { id: 1, color: '#14b8a6', width: '70%' },
    ],
  },
]

export function IllustrationBoard() {
  return (
    <div
      aria-hidden="true"
      className="relative mx-auto w-full max-w-[390px]"
    >
      <div className="relative rounded-xl border border-[#26324a] bg-[#121a2b] p-3 shadow-2xl">
        {/* Browser toolbar */}
        <div className="mb-3 flex items-center justify-between border-b border-[#26324a] pb-3">
          <div className="flex gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#34415d]" />
            <span className="h-1.5 w-1.5 rounded-full bg-[#34415d]" />
            <span className="h-1.5 w-1.5 rounded-full bg-[#34415d]" />
          </div>

          <div className="h-1 w-20 overflow-hidden rounded-full bg-[#26324a]">
            <div className="h-full w-2/3 rounded-full bg-[#6574ff]" />
          </div>
        </div>

        {/* Kanban columns */}
        <div className="grid min-h-[195px] grid-cols-3 gap-2">
          {columns.map((column) => (
            <div
              key={column.title}
              className="rounded-lg bg-[#0d1423] p-2"
            >
              <div className="mb-2 flex items-center justify-between gap-1">
                <div className="flex items-center gap-1">
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: column.color }}
                  />
                  <span className="text-[8px] font-medium whitespace-nowrap text-[#dce5ff]">
                    {column.title}
                  </span>
                </div>

                <span className="text-[8px] text-[#8795b2]">
                  {column.count}
                </span>
              </div>

              <div className="space-y-1.5">
                {column.cards.map((card) => (
                  <div
                    key={card.id}
                    className="relative h-[43px] rounded-md border border-[#2b3651] bg-[#202b43] p-2"
                  >
                    <div
                      className="h-1 rounded bg-[#4c5b7b]"
                      style={{ width: card.width }}
                    />
                    <div className="mt-1.5 h-1 w-1/2 rounded bg-[#394762]" />

                    <span
                      className="absolute right-2 bottom-2 h-2 w-2 rounded-full"
                      style={{ backgroundColor: card.color }}
                    />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* Floating dragged task */}
        <div className="absolute top-[115px] left-[54%] z-10 w-[100px] -rotate-6 rounded-md border-2 border-[#6978ff] bg-[#283659] p-2 shadow-xl">
          <div className="h-1.5 w-3/4 rounded bg-[#64749c]" />
          <div className="mt-2 h-1.5 w-1/2 rounded bg-[#64749c]" />
          <div className="mt-2 h-1.5 w-7 rounded bg-[#b18b35]" />
        </div>

        {/* Cursor */}
        <svg
          className="absolute top-[150px] left-[75%] h-5 w-5 text-white"
          viewBox="0 0 24 24"
          fill="currentColor"
        >
          <path d="M4 2v18l5-5 4 8 3-2-4-7h7L4 2Z" />
        </svg>
      </div>

      {/* Decorative paper airplane */}
      <svg
        className="absolute -top-4 -right-5 h-9 w-9 text-[#7180ff]"
        viewBox="0 0 40 40"
        fill="currentColor"
      >
        <path d="M3 6 37 15 16 21 12 34 9 20 3 6Z" />
      </svg>
    </div>
  )
}
