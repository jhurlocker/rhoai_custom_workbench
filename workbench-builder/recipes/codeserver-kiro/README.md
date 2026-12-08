# VS Code workbench + Kiro CLI

This RHOAI 3.5 code-server workbench includes Kiro CLI (`kiro-cli`), an AI coding
agent for the terminal. Its state and sign-in live in your persistent home.

**Kiro needs outbound HTTPS to AWS and a supported account** (for example AWS
Builder ID or your organization's IAM Identity Center). The recipe can be built
offline from a prepared bundle, but hosted Kiro does not work in an air-gapped
runtime. Ask your administrator to review the current AWS/Kiro endpoints for
your account and region before allowing egress.

## Get started

1. Open **Terminal → New Terminal** in VS Code.
2. Use the documented device flow for a headless workbench:

   ```bash
   kiro-cli login --use-device-flow
   ```

   Follow the displayed code and sign-in URL using a browser on another device.
3. Open your project and start a session:

   ```bash
   cd ~/my-project
   kiro-cli
   ```

4. Ask it to explain your repository or propose tests. Review changes before
   accepting them.

## Useful commands

- `kiro-cli --version` shows the bundled version.
- `kiro-cli --help` lists commands.
- `/help` shows session commands; `/quit` exits.

The administrator records the downloaded official Linux glibc zip, architecture,
version, and SHA-256 in the build bundle. Updates arrive through a new image;
do not self-update inside the workbench. No sign-in is performed while building
or testing the image.

Keep secrets and customer data out of prompts unless your organization permits
that use. Your own `$HOME/README.md` is never replaced on restart.

References: [Kiro installation](https://kiro.dev/docs/getting-started/installation/)
and [Kiro commands](https://kiro.dev/docs/cli/reference/cli-commands/).
