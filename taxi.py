"""GPU Taxi Cloud entry point.

    taxi.py             start the backend and open the window
    taxi.py serve       start the backend only
    taxi.py status      balance and active runtimes
    taxi.py stop        turn off the GPU and verify
"""

import sys

if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] in ("status", "stop", "ssh-proxy"):
        from gpu_taxi_cloud.colab import main

        sys.exit(main(args))
    if args and args[0] == "uninstall":  # internal, used by uninstall-windows
        from gpu_taxi_cloud.uninstall import main

        sys.exit(main(args[1:]))
    if args and args[0] == "serve":
        from gpu_taxi_cloud.server import serve

        sys.exit(serve())
    from gpu_taxi_cloud.launcher import launch

    sys.exit(launch())
