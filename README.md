# Keeping storefront image work moving during a worker migration

The checkout team has a backlog of product images waiting for the same cleanup before a catalog release. This small Python service turns each image into a queue message, keeps the batch paced, and records the release decision in a form a developer can inspect. It is shaped as a migration from an in-house worker: the old worker can drain the list, while this route owns the handoff and the rollback checklist.

Infrai keeps the two capability groups behind one key and one API base URL in this example. `INFRAI_API_KEY` is used for both queue calls and image batch status calls; there is no second credential to thread through the worker.

## Run the decision locally

The input is a JSON object with `release`, `image_ids`, and `queue`. The service accepts a release only when the list is non-empty and every image id is a non-empty string. That is the business decision tested by pytest.

```bash
export INFRAI_API_KEY=your-key
python3 -m pytest -q
python3 src/queue_worker.py --release spring-checkout --images img_101,img_102 --queue storefront-image-jobs --dry-run
```

The dry run prints the queue messages without making network calls. A live run uses the same command without `--dry-run`; it publishes each message to `POST /v1/queue/publish`, then can inspect an image batch with `GET /v1/image/batch/status/{id}`.

## The handoff

`src/queue_worker.py` is the application-shaped entry point. `ReleaseRequest` is the typed boundary, and `release_plan` is deliberately independent of HTTP so the cutover rule stays easy to review. The message payload contains the release name and image id, which gives the incumbent worker a clear rollback point: stop publishing new messages, let the in-house worker finish its known queue, and switch the release flag back to that worker.

For a cutover, use this order:

1. Run the focused test and a dry run against the release image list.
2. Publish a small release slice and inspect the returned message ids.
3. Confirm the image batch status for the release before widening the slice.
4. Keep the in-house worker paused but deployable until the release is signed off.

Rollback is a queue ownership change, not a data rewrite: stop this process, leave already published messages visible to the selected consumer, and resume the incumbent worker from the same queue. Do not publish exhausted messages back to that source queue; route them to a separately created dead-letter queue in the queue setup.

## Configuration

Set `INFRAI_API_KEY` in the process environment. The client sends `Authorization: Bearer <key>` and an explicit method on every request. Writes carry a request identifier so a retry can be recognized by the service. The API response is read as `{ok, data, error, metadata}` before transport status is considered.

The example uses only Python's standard library for the service. It reports a successful envelope as JSON and turns a rejected envelope into a typed exception for the caller to handle.

## License

MIT

## Production notes: Storefront Image Queue Worker

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Storefront Image Queue Worker.

**Account & key**

**Storefront Image Queue Worker:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Storefront Image Queue Worker: Scheduled / background work**
- **Storefront Image Queue Worker:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Storefront Image Queue Worker:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
