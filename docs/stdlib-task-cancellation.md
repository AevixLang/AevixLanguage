# Cooperative scalar task cancellation

A synchronous owner creates a bounded pool with `std:task.open` and
calls `task_submit_cooperative_i64(pool, callback, input)`. The callback
has the same `i64(i64)` signature as a legacy scalar task, may check
`task_cancel_pending()`, and must still satisfy the compiler's bounded
scalar-worker rules. In particular it cannot allocate, do I/O, access shared
state or run arbitrary loops. A direct synchronous call to
`task_cancel_pending()` returns false.

`std:task.request_cancel(pool, job)` returns a typed status:

| Status | Meaning |
| --- | --- |
| `QueuedCanceled` | Callback will not start. Collect its canceled slot. |
| `Requested` | Running cooperative callback has been asked to stop. |
| `TooLate` | Job is already terminal, or a running callback is not cooperative. |
| `InvalidHandle` | Pool or job identifier is stale. |
| `Unavailable` | Target does not support this task pool. |

Cancellation does not interrupt a thread. After `Requested`, the owner
must wait for the callback to return before the slot can be reused. If the
request wins against completion, collection returns `Canceled` without
writing to the output variable. A timed-out wait also leaves that variable
unchanged and does not request cancellation. Closing the pool joins its
workers; legacy `cancel` keeps its queued-only behavior.

## По-русски

Задача, запущенная через `task_submit_cooperative_i64`, может проверять
`task_cancel_pending()` между этапами работы и завершаться сама. Отмена
не прерывает поток. Если отмена успела раньше завершения задачи, её результат
не записывается в переменную вызывающего кода. Таймаут ожидания сам по себе
не отменяет задачу. Пока обработчик не вернулся, его место в очереди не
освобождается. Как и у прежних скалярных задач, произвольные циклы, ввод-вывод
и работа с общей памятью не разрешены.
