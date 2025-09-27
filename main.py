#!/usr/bin/env python3
"""
AWS Environment Grading Script

This script provides a comprehensive check of a student's AWS setup.
It verifies the configuration of VPC, EKS, Kubernetes resources, IAM permissions,
RDS, and DynamoDB. It is designed to be run with student-provided credentials
and handles temporary kubeconfig management to avoid interfering with the
local environment.
"""

import boto3
import subprocess
import sys
import argparse
import os
import tempfile
from botocore.exceptions import ClientError

# --- Default Configuration (can be overridden by command-line arguments) ---
DEFAULT_REGION = "us-east-1"
DEFAULT_CLUSTER_NAME = "innovatemart-eks"

def print_header(title):
    """Prints a formatted header to the console for better readability."""
    print("\n" + "="*60)
    print(f"🔎 {title}")
    print("="*60)

def check_vpc(ec2_client):
    """Checks for VPCs and their associated Subnets in the specified region."""
    print_header("VPC & Subnets")
    try:
        vpcs = ec2_client.describe_vpcs()["Vpcs"]
        if not vpcs:
            print("No VPCs found in this region.")
            return
        for vpc in vpcs:
            print(f"VPC: {vpc['VpcId']} | CIDR: {vpc['CidrBlock']}")

        subnets = ec2_client.describe_subnets()["Subnets"]
        for sn in subnets:
            print(f"  -> Subnet: {sn['SubnetId']} | AZ: {sn['AvailabilityZone']} | Public IP on Launch: {sn['MapPublicIpOnLaunch']}")
    except ClientError as e:
        print(f"An error occurred checking VPCs: {e}")

def check_eks_cluster(eks_client, cluster_name):
    """
    Checks for a specific EKS cluster. If the expected cluster is not found,
    it lists all other clusters available in the region.
    Returns the name of the found cluster or None if not found.
    """
    print_header("EKS Cluster Status")
    try:
        cluster = eks_client.describe_cluster(name=cluster_name)["cluster"]
        print(f"✅ Found expected cluster: {cluster['name']}")
        print(f"   Status: {cluster['status']} | Version: {cluster['version']}")
        return cluster['name']
    except eks_client.exceptions.ResourceNotFoundException:
        print(f"⚠️  Expected cluster '{cluster_name}' not found.")
        try:
            clusters = eks_client.list_clusters()['clusters']
            if clusters:
                print("However, the following clusters were found in the region:")
                for c in clusters:
                    print(f"  - {c}")
            else:
                print("No other EKS clusters were found in this region.")
        except ClientError as e:
            print(f"Could not list other clusters due to an error: {e}")
        return None
    except ClientError as e:
        print(f"An error occurred describing the cluster: {e}")
        return None

def setup_kubeconfig(region, cluster_name, access_key, secret_key, session_token):
    """
    Generates a temporary kubeconfig file for the specified EKS cluster
    using the provided credentials. This prevents interference with the local environment.
    Returns the path to the temporary file.
    """
    print("\nAttempting to configure temporary kubeconfig...")
    try:
        # Create a temporary file that is automatically handled
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp_kubeconfig:
            temp_kubeconfig_path = temp_kubeconfig.name
        
        # Set up environment variables specifically for the AWS CLI subprocess
        cmd_env = os.environ.copy()
        cmd_env['AWS_ACCESS_KEY_ID'] = access_key
        cmd_env['AWS_SECRET_ACCESS_KEY'] = secret_key
        if session_token:
            cmd_env['AWS_SESSION_TOKEN'] = session_token

        # Command to write the cluster configuration to our temporary file
        command = [
            "aws", "eks", "update-kubeconfig",
            "--region", region,
            "--name", cluster_name,
            "--kubeconfig", temp_kubeconfig_path
        ]
        
        # Execute the command
        result = subprocess.run(command, check=True, capture_output=True, text=True, env=cmd_env)
        print("✅ Successfully created temporary kubeconfig.")
        return temp_kubeconfig_path
    except subprocess.CalledProcessError as e:
        print("❌ Failed to configure kubectl.")
        print(f"   Error: {e.stderr.strip()}")
        if os.path.exists(temp_kubeconfig_path):
            os.remove(temp_kubeconfig_path) # Clean up failed attempt
        return None
    except Exception as e:
        print(f"An unexpected error occurred during kubeconfig setup: {e}")
        return None

def check_k8s_resources(kubeconfig_path, access_key, secret_key, session_token):
    """Checks for running Pods and Services using the provided temporary kubeconfig."""
    print_header("Kubernetes Resources")
    if not kubeconfig_path:
        print("Skipping Kubernetes resource check because kubeconfig was not created.")
        return

    # Set up the environment for kubectl, including AWS credentials
    env = os.environ.copy()
    env['KUBECONFIG'] = kubeconfig_path
    env['AWS_ACCESS_KEY_ID'] = access_key
    env['AWS_SECRET_ACCESS_KEY'] = secret_key
    if session_token:
        env['AWS_SESSION_TOKEN'] = session_token

    try:
        print("--- Pods ---")
        # Pass the correctly configured environment to the subprocess
        pods = subprocess.check_output(["kubectl", "get", "pods", "-A", "-o", "wide"], env=env, text=True)
        print(pods)
        
        print("--- Services ---")
        # Pass the same environment to the second subprocess
        services = subprocess.check_output(["kubectl", "get", "svc", "-A"], env=env, text=True)
        print(services)
    except FileNotFoundError:
        print("kubectl command not found. Please ensure it is installed and in your system's PATH.")
    except subprocess.CalledProcessError as e:
        # The stderr from kubectl will now be captured correctly
        print(f"kubectl command failed with error:\n{e.stderr}")
    except Exception as e:
        print(f"An unexpected error occurred while running kubectl: {e}")

def check_current_user_permissions(iam_client, sts_client):
    """
    Checks if the current user (based on provided credentials) has read-only permissions.
    It verifies this by attempting a benign 'write' action which should be denied.
    """
    print_header("Current User Permissions Check")
    try:
        identity = sts_client.get_caller_identity()
        user_arn = identity['Arn']
        print(f"  - Testing permissions for ARN: {user_arn}")

        # Determine if the ARN is for a user or a role to decide which tagging action to use
        # e.g., arn:aws:iam::123456789012:user/someuser
        # e.g., arn:aws:sts::123456789012:assumed-role/somerole/somesession
        resource_full = user_arn.split(':')[-1]
        
        resource_parts = resource_full.split('/')
        resource_type = resource_parts[0]
        
        tag_key = 'grading-script-test'
        tag_value = 'should-fail'
        
        # We perform a test that requires write access. If it fails with AccessDenied, the test passes.
        try:
            if resource_type == 'user':
                user_name = resource_parts[1]
                print(f"  - ARN is a user. Attempting to tag user '{user_name}'...")
                iam_client.tag_user(UserName=user_name, Tags=[{'Key': tag_key, 'Value': tag_value}])
                
                # If this succeeds, it's a failure for a read-only policy
                print(f"  - ❌ TEST FAILED: Credentials have write permissions (iam:TagUser).")
                iam_client.untag_user(UserName=user_name, TagKeys=[tag_key])
                print("  - Cleaned up test tag.")

            elif resource_type == 'assumed-role':
                role_name = resource_parts[1]
                print(f"  - ARN is an assumed role. Attempting to tag role '{role_name}'...")
                iam_client.tag_role(RoleName=role_name, Tags=[{'Key': tag_key, 'Value': tag_value}])
                
                # If this succeeds, it's a failure for a read-only policy
                print(f"  - ❌ TEST FAILED: Credentials have write permissions (iam:TagRole).")
                iam_client.untag_role(RoleName=role_name, TagKeys=[tag_key])
                print("  - Cleaned up test tag.")
            else:
                print(f"  - ⚠️  Could not determine how to test write permissions for resource type '{resource_type}'. Skipping write test.")
                return

        except ClientError as e:
            if e.response["Error"]["Code"] == "AccessDenied":
                print("  - ✅ TEST PASSED: Credentials correctly denied permission for a write action.")
            else:
                # Handle other potential AWS errors during the test
                print(f"  - ❌ TEST FAILED with an unexpected AWS error during write attempt: {e}")

    except ClientError as e:
        print(f"An error occurred getting caller identity: {e}")

def check_managed_databases(rds_client, dynamodb_client, elasticache_client):
    """Checks for provisioned RDS instances, DynamoDB tables, and ElastiCache clusters."""
    print_header("Managed Databases & Caches")
    # --- RDS Check ---
    try:
        dbs = rds_client.describe_db_instances()["DBInstances"]
        if dbs:
            for db in dbs:
                print(f"RDS: {db['DBInstanceIdentifier']} | Engine: {db['Engine']} | Status: {db['DBInstanceStatus']}")
        else:
            print("No RDS instances found.")
    except ClientError as e:
        print(f"An error occurred checking RDS: {e}")

    print("-" * 25) # Separator

    # --- DynamoDB Check ---
    try:
        tables = dynamodb_client.list_tables()["TableNames"]
        if tables:
            print("DynamoDB Tables:", ", ".join(tables))
        else:
            print("No DynamoDB tables found.")
    except ClientError as e:
        print(f"An error occurred checking DynamoDB: {e}")
        
    print("-" * 25) # Separator
    
    # --- ElastiCache Check ---
    try:
        clusters = elasticache_client.describe_cache_clusters()['CacheClusters']
        if clusters:
            for cluster in clusters:
                print(f"ElastiCache: {cluster['CacheClusterId']} | Engine: {cluster['Engine']} {cluster['EngineVersion']} | Status: {cluster['CacheClusterStatus']}")
        else:
            print("No ElastiCache (Redis) clusters found.")
    except ClientError as e:
        print(f"An error occurred checking ElastiCache: {e}")

def main():
    """Main execution function to parse arguments and run checks."""
    parser = argparse.ArgumentParser(description="AWS Environment Grading Script")
    parser.add_argument("--access-key", required=True, help="Student's AWS Access Key ID")
    parser.add_argument("--secret-key", required=True, help="Student's AWS Secret Access Key")
    parser.add_argument("--session-token", help="AWS Session Token (if using temporary credentials)")
    parser.add_argument("--region", default=DEFAULT_REGION, help=f"AWS Region (default: {DEFAULT_REGION})")
    parser.add_argument("--cluster-name", default=DEFAULT_CLUSTER_NAME, help=f"EKS Cluster Name to check (default: {DEFAULT_CLUSTER_NAME})")
    
    args = parser.parse_args()

    # --- Initialize Boto3 Session with provided credentials ---
    try:
        session = boto3.Session(
            aws_access_key_id=args.access_key,
            aws_secret_access_key=args.secret_key,
            aws_session_token=args.session_token,
            region_name=args.region
        )
        # Verify credentials by making a simple call to STS
        sts = session.client("sts")
        identity = sts.get_caller_identity()
        print(f"--- Running checks as IAM identity: {identity['Arn']} ---")
    except ClientError as e:
        print(f"❌ Error setting up AWS session. Please check credentials. Details: {e}")
        sys.exit(1)

    # --- Create service clients from the session ---
    ec2_client = session.client("ec2")
    eks_client = session.client("eks")
    iam_client = session.client("iam")
    rds_client = session.client("rds")
    dynamodb_client = session.client("dynamodb")
    elasticache_client = session.client("elasticache")

    # --- Run all checks ---
    check_vpc(ec2_client)
    
    found_cluster_name = check_eks_cluster(eks_client, args.cluster_name)
    
    kubeconfig_path = None
    try:
        if found_cluster_name:
            kubeconfig_path = setup_kubeconfig(
                args.region, 
                found_cluster_name, 
                args.access_key, 
                args.secret_key, 
                args.session_token
            )
            # Pass the credentials to the function
            check_k8s_resources(
                kubeconfig_path, 
                args.access_key, 
                args.secret_key, 
                args.session_token
            ) # Call to print the skip message
        else:
            # Update the call to match the new function signature
            check_k8s_resources(None, None, None, None) # Call to print the skip message

        check_current_user_permissions(iam_client, sts)
        check_managed_databases(rds_client, dynamodb_client, elasticache_client)
    finally:
        # --- Cleanup: Ensure temporary kubeconfig is always deleted ---
        if kubeconfig_path and os.path.exists(kubeconfig_path):
            os.remove(kubeconfig_path)
            print(f"\n🗑️  Temporary kubeconfig file has been deleted.")
    
    print("\nCheck completed ✅")

if __name__ == "__main__":
    main()

# Run with:
# uv run main.py --access-key <ACCESS_KEY> --secret-key <SECRET_KEY> [--session-token <SESSION_TOKEN>] [--region <REGION>] [--cluster-name <CLUSTER_NAME>]
