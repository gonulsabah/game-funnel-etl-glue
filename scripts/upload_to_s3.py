"""
upload_to_s3.py

Local'de uretilen event verisini (data/raw/events/dt=.../events.jsonl)
S3'teki raw bucket'a yukler. Klasor yapisini (dt= partition'lari) korur.

Kullanim:
    python3 scripts/upload_to_s3.py --bucket game-funnel-etl-glue-raw-xxx

On sart:
    AWS credentials'in yapilandirilmis olmasi gerekir. Terminal'de:
        aws configure
    ile Access Key / Secret Key / Region girilmeli. (AWS CLI kurulu olmali.)
"""

import argparse
import os

import boto3

LOCAL_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "events")
S3_PREFIX = "events"  # bucket icindeki hedef klasor


def upload_directory(bucket_name: str, local_dir: str, s3_prefix: str):
    s3 = boto3.client("s3")
    uploaded_count = 0

    for root, _, files in os.walk(local_dir):
        for filename in files:
            local_path = os.path.join(root, filename)

            # Local path'i S3 key'ine cevir, dt= partition klasorlerini koru
            relative_path = os.path.relpath(local_path, local_dir)
            s3_key = f"{s3_prefix}/{relative_path}".replace(os.sep, "/")

            print(f"Uploading {local_path} -> s3://{bucket_name}/{s3_key}")
            s3.upload_file(local_path, bucket_name, s3_key)
            uploaded_count += 1

    print(f"\nDone. {uploaded_count} files uploaded to s3://{bucket_name}/{s3_prefix}/")


def main():
    parser = argparse.ArgumentParser(description="Upload raw event data to S3")
    parser.add_argument("--bucket", required=True, help="Target S3 bucket name (raw bucket)")
    args = parser.parse_args()

    if not os.path.isdir(LOCAL_DATA_DIR):
        raise SystemExit(
            f"Local data directory not found: {LOCAL_DATA_DIR}\n"
            f"Once generate_events.py first calistir."
        )

    upload_directory(args.bucket, LOCAL_DATA_DIR, S3_PREFIX)


if __name__ == "__main__":
    main()
