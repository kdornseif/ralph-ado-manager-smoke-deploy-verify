export default function HomePage() {
  return (
    <div>
      <h2>Welcome to ADO Manager</h2>
      <p>
        ADO Manager is a governed, AI-assisted change pipeline for Azure DevOps
        configuration. Use the sidebar to navigate.
      </p>
      <ul>
        <li>
          <strong>Settings</strong> -- configure your ADO organization
          connection.
        </li>
        <li>
          <strong>New Change Set</strong> -- describe a configuration change in
          plain language and let AI produce a draft.
        </li>
        <li>
          <strong>Change Catalog</strong> -- browse, search, approve, and apply
          past change sets.
        </li>
      </ul>
    </div>
  );
}
