import { PageContainer } from '../../components/layout/PageContainer'
import { FileList } from '../../components/files/FileList'

export default function FilesPage() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <div className="mb-8">
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
          Student portal
        </p>
        <h1 className="text-3xl font-bold text-blue-900">My Files</h1>
        <p className="text-sm text-gray-500 mt-1">
          All documents you have uploaded to the platform.
        </p>
      </div>

      <FileList />
    </PageContainer>
  )
}
