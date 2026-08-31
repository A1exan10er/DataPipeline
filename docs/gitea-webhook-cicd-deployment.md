# DataPipeline fixed Gitea webhook CI/CD

DataPipeline uses the same fixed host-side webhook pattern as QualityCheck.
Gitea Actions, a Gitea Runner, SSH deployment, and the Generic Package Registry
are not part of the steady-state release flow.

~~~text
reviewed PR merge to master
  -> HMAC push webhook on 172.20.0.1:4014
  -> exact SHA from the local Gitea bare repository
  -> isolated Docker verification and Python 3.10 wheelhouse build
  -> checksum-verified immutable local artifact
  -> fixed root-owned deployer run as xinzhi
  -> DCS and task-catalog preflight
  -> atomic release switch, service restart, and health checks
  -> rollback on failure
  -> Gitea commit status and read-only status page on port 4015
~~~

Repository code is never executed directly by the host webhook server. The
host runs only the reviewed, root-owned programs under `/usr/local/libexec`.
The build receives no production configuration, webhook secret, Gitea token,
task-database password, output directory, or application systemd control.

## Persistent credentials

Only these CI/CD credentials are stored on the production host:

~~~text
/home/xinzhi/DataPipeline-deploy/webhook/secret
/home/xinzhi/.config/datapipeline/gitea-status-token
~~~

The first value authenticates Gitea webhook deliveries. The second belongs to
a dedicated bot that can write commit status only for practical purposes. Since
Gitea 1.26 requires `write:repository` for that API, restrict the bot to this
repository, protect `master` against bot pushes, and grant no administration,
Actions, packages, or organization permissions. Both files must be `0600` and
owned by `xinzhi`.

The existing `/home/xinzhi/.qa_task_db_env` remains the production source of
task-catalog credentials. It provides the same task compatibility records as
the admin task API without storing an admin API access token in the repository
or artifact. The deployer requires the catalog to be reachable before stopping
any application service.

## One-time maintainer installation

1. Create the webhook secret and status-bot token as `xinzhi`. Confirm the
   existing DCS configuration, task-database environment, and persistent
   outputs directory are present.
2. From the reviewed commit, run
   `deploy/bootstrap_datapipeline_artifact_deploy.sh` as `xinzhi`. It validates
   file ownership, the local bare repository, free ports 4014/4015, Docker, and
   protected directory permissions. It neither installs nor deploys anything.
3. Review and verify
   `deploy/webhook/datapipeline-webhook-deploy-v1.sha256`.
4. Run `deploy/install_datapipeline_webhook_cicd.sh` once as root. It installs
   only the checksum-pinned control files and user units; it does not deploy a
   new application release or restart the listener.
5. Add one Gitea Push webhook for
   `http://172.20.0.1:4014/gitea/datapipeline`, using the same HMAC secret.
6. Run `deploy/webhook/datapipeline_webhook_safety_test.sh` as `xinzhi`. It
   never sends an in-scope payload and therefore cannot start a deployment.
7. After the safety test passes, stop and disable
   `gitea-runner-datapipeline-prod.service`. Keep its files temporarily for a
   recoverable cutover, but do not leave the runner active.
8. Disable Gitea Actions for this repository. The workflow files are removed
   in the webhook cutover commit, preventing duplicate master deployments.

The installer requires the `xinzhi` user-systemd bus. Enable linger once if it
is not already available. Routine deployments after installation need no root,
SSH, server terminal command, runner registration token, or manual webhook call.

## First and routine deployments

Publish the reviewed feature branch using a local repository-write PAT through
Git's credential prompt/helper. Do not embed the PAT in the remote URL or paste
it into logs or chat. Merge the PR to `master` only after the maintainer has
completed the installation and safety test.

The first genuine post-install merge supplies the first deployment event.
Webhooks do not replay earlier pushes. Gitea's Test Push Event uses an all-zero
SHA and is correctly ignored as a branch deletion; never weaken the SHA/ref
checks or manually forge a master push.

Each accepted event links the Gitea commit status to:

~~~text
http://192.168.50.209:4015/deploy-status/<full-sha>
~~~

The status service allows only loopback and `192.168.50.0/24`, accepts only an
exact SHA path, follows no symlinks, shows at most 400 sanitized log lines, and
has no deployment or token operation. A newer `master` commit supersedes an
older waiting job, and a successfully completed SHA is idempotent.

## Acceptance after the multi-robot fix deploys

Confirm the exact merged SHA reports success, the dashboard is healthy, and
the listener has a RabbitMQ consumer. Then observe a new ARX5 episode for a task
whose `compatible_device_types` contains both `双臂` and `umi`; Phase 1 must
accept ARX5 and retain both normalized categories. Dry-run the date-scoped
`requeue-task-robot-mismatch` command before applying it, and verify the new
timestamped output plus dashboard reprocessing history.
