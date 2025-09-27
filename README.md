# AWS Environment Grading Script

This project provides a Python script to **grade and verify a student's AWS environment**. It checks the configuration and status of key AWS resources such as VPCs, EKS clusters, Kubernetes resources, IAM permissions, RDS, DynamoDB, and ElastiCache. The script is designed for instructors or graders to quickly assess whether a student's AWS setup meets assignment requirements.

## Features

- **VPC & Subnet Check:** Lists all VPCs and their subnets in the specified region.
- **EKS Cluster Check:** Verifies the existence and status of a specific EKS cluster.
- **Kubernetes Resources:** Lists running pods and services in the EKS cluster using a temporary kubeconfig.
- **IAM Permissions Test:** Ensures the provided credentials are read-only by attempting a benign write action.
- **Managed Databases:** Lists RDS instances, DynamoDB tables, and ElastiCache clusters.

## Requirements

- Python 3.7+
- [boto3](https://boto3.amazonaws.com/v1/documentation/api/latest/index.html)
- AWS CLI (`aws`)
- kubectl

## Installation

### 1. Run Directly with Python

If you already have Python 3.7+ and dependencies installed globally:

```sh
pip install boto3
python main.py --access-key <ACCESS_KEY> --secret-key <SECRET_KEY> [--session-token <SESSION_TOKEN>] [--region <REGION>] [--cluster-name <CLUSTER_NAME>]
```

---

### 2. Using a Python Virtual Environment (venv)

Recommended to avoid polluting your global Python environment:

```sh
python3 -m venv venv
source venv/bin/activate
pip install boto3
python main.py --access-key <ACCESS_KEY> --secret-key <SECRET_KEY> [--session-token <SESSION_TOKEN>] [--region <REGION>] [--cluster-name <CLUSTER_NAME>]
```

To deactivate the venv when done:

```sh
deactivate
```

---

### 3. Using [uv](https://github.com/astral-sh/uv) (Fast Python package manager)

If you have `uv` installed, you can run the script and install dependencies in one step:

```sh
uv pip install boto3
uv run main.py --access-key <ACCESS_KEY> --secret-key <SECRET_KEY> [--session-token <SESSION_TOKEN>] [--region <REGION>] [--cluster-name <CLUSTER_NAME>]
```

---

**Note:**  
- Ensure `aws` CLI and `kubectl` are installed and available in your system's PATH for full functionality.
- Replace the placeholders (`<ACCESS_KEY>`, `<SECRET_KEY>`, etc.) with actual values.

## Usage

Run the script with the student's AWS credentials:

```sh
python main.py --access-key <ACCESS_KEY> --secret-key <SECRET_KEY> [--session-token <SESSION_TOKEN>] [--region <REGION>] [--cluster-name <CLUSTER_NAME>]
```

- `--access-key`: Student's AWS Access Key ID (required)
- `--secret-key`: Student's AWS Secret Access Key (required)
- `--session-token`: AWS Session Token (if using temporary credentials)
- `--region`: AWS Region (default: `us-east-1`)
- `--cluster-name`: EKS Cluster Name to check (default: `innovatemart-eks`)

**Example:**

```sh
python main.py --access-key AKIA... --secret-key abc123... --region eu-west-1 --cluster-name my-eks-cluster
```

## Notes

- The script creates a temporary kubeconfig file for Kubernetes checks and deletes it after use.
- It does not modify any AWS resources except for a temporary tag (which is immediately removed) to test IAM permissions.
- Make sure the provided credentials have at least read-only access to the relevant AWS services.

## License

MIT License