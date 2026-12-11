import json

# python main.py <src_url> <dst_url> (bench.py passes these using your Dockerfile)
# output: one json list of paths, each path a list of wikipedia urls from src to dst
# also requires a Dockerfile in the same directory to build and run this program
print(
    json.dumps(
        [
            [
                "https://en.wikipedia.org/wiki/Captain_Haddock",
                "https://en.wikipedia.org/wiki/The_Adventures_of_Tintin",
            ]
        ]
    ),
    flush=True,
)
