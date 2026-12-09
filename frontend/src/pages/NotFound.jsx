import { Link } from 'react-router-dom'
import PageLayout from '../components/layout/PageLayout'

export default function NotFound() {
  return (
    <PageLayout
      title="Page Not Found"
      breadcrumb="404"
      description="The page you're looking for could not be found."
      noindex
    >
      <div className="page-content" style={{ maxWidth: 520, margin: '0 auto', textAlign: 'center', padding: '48px 0' }}>
        <h2 style={{ fontSize: 42, marginBottom: 12 }}>404</h2>
        <p style={{ marginBottom: 24 }}>
          We couldn't find that page. It may have moved or the link may be out of date.
        </p>
        <Link to="/" className="btn-primary">
          Back to Home
        </Link>
      </div>
    </PageLayout>
  )
}
