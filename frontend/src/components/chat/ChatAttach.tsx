import { IconButton, Text } from '@chakra-ui/react'
import { useAui } from '@assistant-ui/react'
import { useRef, useState, type ChangeEvent } from 'react'
import { LuPaperclip } from 'react-icons/lu'
import { ApiError } from '../../api'
import { useImportSource } from '../../screens/sources/sourcesApi'

const MAX_BYTES = 10 * 1024 * 1024 // the server's own cap; checked here so a big file is not uploaded just to be refused

const failure = (error: unknown) => {
  const detail = error instanceof ApiError && typeof (error.body as { detail?: unknown })?.detail === 'string' ? (error.body as { detail: string }).detail : ''
  return detail || 'The file could not be imported.'
}

/**
 * The composer's file picker. The browser uploads the file through the import route, then the chat is told its name, never a path:
 * the model only ever sees the source name and reads the rest with its own tools.
 */
export function useAttach() {
  const aui = useAui()
  const add = useImportSource()
  const [notice, setNotice] = useState('')

  const attach = (file: File) => {
    if (file.size > MAX_BYTES) return setNotice(`${file.name} is over 10 MB.`)
    setNotice('')
    add.mutate({ kind: 'file', file }, {
      onSuccess: () => {
        setNotice(`Imported ${file.name}`)
        // The import may still be reading the file, so the model checks its state before it answers.
        aui.thread().append({ role: 'user', content: [{ type: 'text', text: `I added the file ${file.name}. It may still be importing; check its state with get_source first.` }] })
      },
      onError: (error) => setNotice(failure(error)),
    })
  }
  return { attach, importing: add.isPending, notice }
}

export function AttachButton({ attach, disabled }: { attach: (file: File) => void; disabled: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const choose = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = '' // so choosing the same file again fires a change
    if (file) attach(file)
  }
  return (
    <>
      <IconButton aria-label="Attach a file" size="sm" variant="ghost" color="app.text3" _hover={{ bg: 'app.hover', color: 'app.text' }} disabled={disabled} onClick={() => input.current?.click()}>
        <LuPaperclip />
      </IconButton>
      <input ref={input} type="file" hidden data-testid="chat-file" accept=".pdf,.docx,.txt,.md" onChange={choose} />
    </>
  )
}

/** What the import is doing or did, above the composer. */
export function AttachStatus({ importing, notice }: { importing: boolean; notice: string }) {
  const text = importing ? 'Importing…' : notice
  return text ? <Text role="status" fontSize="xs" color="app.muted" pt="2">{text}</Text> : null
}
