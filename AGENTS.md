# Project B operating instructions

- For AWS sign-in, use the Codex in-app browser. Reuse the existing AWS console session when possible. Do not open an external browser or a visible PowerShell login window.
- The owner enters passwords and MFA codes. Never ask the owner to paste an authorization code, password, token, account ID, or resource identifier into chat.
- CLI commands may run after browser-based short-term authorization, always under the Project B restricted deployer role. Do not create access keys or broaden permissions.
- Do not read, modify, or depend on resources in `ap-southeast-2`, NZ Migration Data Product resources, or its Terraform state.
- Before any Terraform apply or destroy, show the actual plan summary and obtain the required PM approval.
- Keep account IDs, ARNs, email addresses, bucket names, credentials, and authorization codes out of chat, documentation, screenshots, and commits.
- For any AWS CLI call that may take longer than 60 seconds, set `AWS_MAX_ATTEMPTS=1` and `--cli-read-timeout` to at least 330 seconds. Wait for a clear result and verify state before issuing another call; after an ambiguous result, use read-only checks instead of retrying blindly.
