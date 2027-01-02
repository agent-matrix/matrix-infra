# LM-002 offline integration profile

Run from the matrix-infra repository root on Linux with Python 3.10+ and util-linux `unshare`. The host must allow unprivileged user and network namespaces. An isolation failure stops the check. No Docker daemon, downloads, cluster, cloud login or service credentials are required.

```sh
make living-matrix
python3 -I -S -B scripts/living_matrix_profile.py --stop-verifier
python3 -m unittest discover -s tests -p test_living_matrix_profile.py
```

The first two commands emit one JSON receipt each. The normal command expects a simulated pass. The fault injection command stops the verifier after the driver replies and expects an uncertain verdict. Each command returns zero for its expected outcome, 1 for an unexpected verdict and 2 for a profile or startup failure. Check the verdict and the mode before interpreting the exit code. Neither result is eligible for publication.

## What runs

The profile uses a fixed synthetic clock and the six separate [LM-001 records](https://github.com/agent-matrix/matrix-os/blob/02880eb2e4d20caffa37be8c1275608104854a6e/tests/fixtures/hello.json). It exercises context recall, planning, policy, budget, compilation, workflow creation, one simulated tool call and verification. The local OS and verifier paths are fixture endpoints. Other paths model the existing OS requests. The driver returns a simulated terminal result in one exchange. There is no live server call, external billing, or badge update.

`services.json` pins the provider revisions used as interface references. Every entry explicitly selects stub mode. The shared cached image is the exact Python source in `stub.py`. Its `image_digest` is the SHA-256 of those bytes. No OCI images are pulled or run. The same image handles one role per worker. Adding an isolated provider requires a separately reviewed adapter and new tests. Changing a mode string cannot enable it.

A run gets a unique label and a private temporary directory. Each worker starts with a minimal environment, a new Linux network namespace without external interfaces, and one private Unix socket pair. The runner probes all workers before dispatch. It never uses a network URL or command from the manifest. Each endpoint can handle one request after the probe. The report retains the shared OS trace, separate workflow and job IDs, pins, service responses by digest and exit codes. The controller closes the sockets, reaps its own process handles and removes only its run directory, including after a failed probe.

These namespaces isolate networking for the bundled trusted test code. They do not isolate the filesystem or authorize running an untrusted MCP package.

## Refresh or roll back

1. Review the upstream commit and compare its wire contract with the local routes. Update the exact revision in the profile.
2. Keep the fixture byte-identical to the reviewed OS source. Use `sha256sum fixtures/living-matrix/{hello.json,stub.py}` to check the fixture and image. If the fixture changes, review the expectations and update the code pin as well as the profile.
3. Repeat both runs and the tests. Confirm that the labels differ, both verdicts match expectations, and `publication_eligible` stays false.
4. To roll back, stop invoking the target and revert this change. There is no shared service or network to delete. Existing deployment targets are independent of this profile.
