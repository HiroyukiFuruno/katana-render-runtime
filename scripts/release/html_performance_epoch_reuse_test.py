from __future__ import annotations

import unittest

import epoch_reuse_capacity
import epoch_reuse_context
import epoch_reuse_transport
import epoch_reuse_worker


class DeclaredInputsTest(
    epoch_reuse_capacity.EpochCapacityCases,
    epoch_reuse_context.EpochContextCases,
    epoch_reuse_transport.EpochTransportCases,
    epoch_reuse_worker.EpochWorkerCases,
):
    pass


if __name__ == "__main__":
    unittest.main()
