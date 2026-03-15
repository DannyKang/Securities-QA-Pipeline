import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as neptune from 'aws-cdk-lib/aws-neptune';
import * as opensearchserverless from 'aws-cdk-lib/aws-opensearchserverless';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { RESOURCE_NAMES } from '../config/constants';

export interface DataStackProps extends cdk.StackProps {
  readonly vpc: ec2.IVpc;
  readonly neptuneSecurityGroup: ec2.ISecurityGroup;
  readonly neptuneMinCapacity: number;
  readonly neptuneMaxCapacity: number;
}

export class DataStack extends cdk.Stack {
  public readonly neptuneCluster: neptune.CfnDBCluster;
  public readonly neptuneClusterEndpoint: string;
  public readonly neptuneClusterPort: string;
  public readonly opensearchCollectionArn: string;
  public readonly opensearchCollectionEndpoint: string;
  public readonly documentsBucket: s3.IBucket;
  public readonly parsedBucket: s3.IBucket;

  constructor(scope: Construct, id: string, props: DataStackProps) {
    super(scope, id, props);

    const dataSubnets = props.vpc.selectSubnets({
      subnetType: ec2.SubnetType.PRIVATE_ISOLATED,
    });

    // =========================================
    // Neptune Serverless
    // =========================================

    const neptuneSubnetGroup = new neptune.CfnDBSubnetGroup(this, 'NeptuneSubnetGroup', {
      dbSubnetGroupDescription: 'Neptune Serverless subnet group',
      dbSubnetGroupName: RESOURCE_NAMES.NEPTUNE_SUBNET_GROUP,
      subnetIds: dataSubnets.subnetIds,
    });

    this.neptuneCluster = new neptune.CfnDBCluster(this, 'NeptuneCluster', {
      dbClusterIdentifier: RESOURCE_NAMES.NEPTUNE_CLUSTER,
      engineVersion: '1.3.2.1',
      dbSubnetGroupName: neptuneSubnetGroup.dbSubnetGroupName,
      vpcSecurityGroupIds: [props.neptuneSecurityGroup.securityGroupId],
      iamAuthEnabled: true,
      storageEncrypted: true,
      serverlessScalingConfiguration: {
        minCapacity: props.neptuneMinCapacity,
        maxCapacity: props.neptuneMaxCapacity,
      },
      backupRetentionPeriod: 7,
      deletionProtection: false, // Demo environment
    });
    this.neptuneCluster.addDependency(neptuneSubnetGroup);

    // Neptune Serverless Instance (required for cluster endpoint to be active)
    const neptuneInstance = new neptune.CfnDBInstance(this, 'NeptuneInstance', {
      dbInstanceIdentifier: `${RESOURCE_NAMES.NEPTUNE_CLUSTER}-instance`,
      dbInstanceClass: 'db.serverless',
      dbClusterIdentifier: this.neptuneCluster.dbClusterIdentifier!,
    });
    neptuneInstance.addDependency(this.neptuneCluster);

    this.neptuneClusterEndpoint = this.neptuneCluster.attrEndpoint;
    this.neptuneClusterPort = this.neptuneCluster.attrPort;

    // =========================================
    // OpenSearch Serverless (AOSS) Collection
    // =========================================

    const collectionName = RESOURCE_NAMES.OPENSEARCH_COLLECTION;

    // Encryption policy — required before creating the collection
    const encryptionPolicy = new opensearchserverless.CfnSecurityPolicy(this, 'AossEncryptionPolicy', {
      name: `${collectionName}-enc`,
      type: 'encryption',
      policy: JSON.stringify({
        Rules: [
          {
            Resource: [`collection/${collectionName}`],
            ResourceType: 'collection',
          },
        ],
        AWSOwnedKey: true,
      }),
    });

    // Network policy — public access for now
    const networkPolicy = new opensearchserverless.CfnSecurityPolicy(this, 'AossNetworkPolicy', {
      name: `${collectionName}-net`,
      type: 'network',
      policy: JSON.stringify([
        {
          Rules: [
            {
              Resource: [`collection/${collectionName}`],
              ResourceType: 'collection',
            },
            {
              Resource: [`collection/${collectionName}`],
              ResourceType: 'dashboard',
            },
          ],
          AllowFromPublic: true,
        },
      ]),
    });

    // AOSS Collection (VECTORSEARCH)
    const aossCollection = new opensearchserverless.CfnCollection(this, 'AossCollection', {
      name: collectionName,
      type: 'VECTORSEARCH',
      description: 'Securities GraphRAG vector search collection',
    });
    aossCollection.addDependency(encryptionPolicy);
    aossCollection.addDependency(networkPolicy);

    // NOTE: Data access policy is NOT created here because it needs the
    // EKS IRSA role ARN which is created in the EKS stack. Create it
    // post-deploy or in a separate custom resource / script.

    this.opensearchCollectionArn = aossCollection.attrArn;
    this.opensearchCollectionEndpoint = aossCollection.attrCollectionEndpoint;

    // =========================================
    // S3 Buckets
    // =========================================

    const commonBucketProps: Partial<s3.BucketProps> = {
      encryption: s3.BucketEncryption.S3_MANAGED,
      versioned: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    };

    this.documentsBucket = new s3.Bucket(this, 'DocumentsBucket', {
      ...commonBucketProps,
      bucketName: `${RESOURCE_NAMES.DOCUMENTS_BUCKET}-${this.account}-${this.region}`,
    });

    this.parsedBucket = new s3.Bucket(this, 'ParsedDataBucket', {
      ...commonBucketProps,
      bucketName: `${RESOURCE_NAMES.PARSED_BUCKET}-${this.account}-${this.region}`,
    });

    // =========================================
    // Outputs
    // =========================================

    new cdk.CfnOutput(this, 'NeptuneClusterEndpoint', {
      value: this.neptuneClusterEndpoint,
      exportName: 'SecGraphRAG-NeptuneClusterEndpoint',
    });
    new cdk.CfnOutput(this, 'NeptuneClusterPort', {
      value: this.neptuneClusterPort,
      exportName: 'SecGraphRAG-NeptuneClusterPort',
    });
    new cdk.CfnOutput(this, 'OpenSearchCollectionEndpoint', {
      value: this.opensearchCollectionEndpoint,
      exportName: 'SecGraphRAG-OpenSearchCollectionEndpoint',
    });
    new cdk.CfnOutput(this, 'OpenSearchCollectionArn', {
      value: this.opensearchCollectionArn,
      exportName: 'SecGraphRAG-OpenSearchCollectionArn',
    });
    new cdk.CfnOutput(this, 'DocumentsBucketName', {
      value: this.documentsBucket.bucketName,
      exportName: 'SecGraphRAG-DocumentsBucketName',
    });
    new cdk.CfnOutput(this, 'ParsedBucketName', {
      value: this.parsedBucket.bucketName,
      exportName: 'SecGraphRAG-ParsedDataBucketName',
    });
  }
}
