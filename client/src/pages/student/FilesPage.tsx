import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { FileList } from '../../components/files/FileList'

export default function FilesPage() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="My Files"
        subtitle="All documents you have uploaded to the platform"
      />
      <div className="pr-fade-in-up" style={{ animationDelay: '0.1s' }}>
        <FileList />
      </div>
    </PageContainer>
  )
}
