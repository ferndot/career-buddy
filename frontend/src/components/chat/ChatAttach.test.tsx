import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch, queryClient } from '../../api'
import read from '../../test/fixtures/chat-read.sse?raw'
import { renderApp } from '../../test/render'
import { ChatSidebar } from './ChatSidebar'

// The API module is the seam: the upload goes through apiFetch, the chat run through fetch.
vi.mock('../../api', async (original) => ({ ...(await original<typeof import('../../api')>()), apiFetch: vi.fn() }))
const upload = vi.mocked(apiFetch)

const chatRun = () => Promise.resolve(new Response(read, { headers: { 'content-type': 'text/event-stream' } }))

function attach(file: File) {
  renderApp(<ChatSidebar open onClose={() => {}} />)
  fireEvent.change(screen.getByTestId('chat-file'), { target: { files: [file] } })
}

const resume = () => new File(['Jane Doe'], 'resume.txt', { type: 'text/plain' })

beforeEach(() => {
  queryClient.clear()
  upload.mockResolvedValue({ facts: 4 })
})
afterEach(() => {
  vi.unstubAllGlobals()
  upload.mockReset()
})

describe('chat file picker', () => {
  it('offers the four file types the import route reads', () => {
    renderApp(<ChatSidebar open onClose={() => {}} />)
    expect(screen.getByRole('button', { name: 'Attach a file' })).toBeInTheDocument()
    expect(screen.getByTestId('chat-file')).toHaveAttribute('accept', '.pdf,.docx,.txt,.md')
  })

  it('posts the file as multipart to the import route', async () => {
    attach(resume())
    await waitFor(() => expect(upload).toHaveBeenCalledTimes(1))
    const [path, init] = upload.mock.calls[0]
    expect(path).toBe('/api/import/file')
    expect(init?.method).toBe('POST')
    expect((init?.body as FormData).get('file')).toMatchObject({ name: 'resume.txt' })
  })

  it('says which file was imported', async () => {
    attach(resume())
    expect(await screen.findByText('Imported resume.txt')).toBeInTheDocument()
  })

  it('tells the model the file name and sends no path', async () => {
    const run = vi.fn((_url: string, _init: { body: string }) => chatRun())
    vi.stubGlobal('fetch', run)
    attach(resume())
    await waitFor(() => expect(run).toHaveBeenCalledTimes(1))
    const { messages } = JSON.parse(run.mock.calls[0][1].body)
    expect(messages).toMatchObject([{ role: 'user', content: 'I added the file resume.txt. It may still be importing; check its state with get_source first.' }])
  })

  it('refuses a file over 10 MB without uploading it', async () => {
    attach(new File([new Uint8Array(10 * 1024 * 1024 + 1)], 'huge.pdf'))
    expect(await screen.findByText('huge.pdf is over 10 MB.')).toBeInTheDocument()
    expect(upload).not.toHaveBeenCalled()
  })

  it('shows the reason the server gives and sends nothing to the chat', async () => {
    const run = vi.fn(chatRun)
    vi.stubGlobal('fetch', run)
    upload.mockRejectedValue(new ApiError(415, { detail: 'Unsupported file type: use PDF, DOCX, TXT or MD' }))
    attach(new File(['x'], 'cv.rtf'))
    expect(await screen.findByText('Unsupported file type: use PDF, DOCX, TXT or MD')).toBeInTheDocument()
    expect(run).not.toHaveBeenCalled()
  })

  it('shows Importing and disables Send while the upload runs', async () => {
    upload.mockReturnValue(new Promise(() => {}))
    renderApp(<ChatSidebar open onClose={() => {}} />)
    fireEvent.change(screen.getByRole('textbox', { name: 'Message' }), { target: { value: 'hello' } })
    expect(screen.getByRole('button', { name: 'Send' })).toBeEnabled()
    fireEvent.change(screen.getByTestId('chat-file'), { target: { files: [resume()] } })
    expect(await screen.findByText('Importing…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })
})
