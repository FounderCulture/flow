import boto3
import os


def upload_slack_file_to_s3(file, logger, bucket='flowbot'):
    import requests
    url = file['url_private_download']
    responses = requests.get(
        url,
        headers={'Authorization': 'Bearer %s' % os.environ['SLACK_BOT_TOKEN']})
    filename, file_extension = os.path.splitext(file['url_private_download'])
    object_key = str(hash(url)) + file_extension
    object_name_to_upload = os.path.join('/tmp/', object_key)
    with open(object_name_to_upload, "wb") as f:
        f.write(responses.content)

    s3_client = boto3.client('s3')
    presigned_url_response = s3_client.generate_presigned_post(Bucket=bucket,
                                                               Key=object_key,
                                                               ExpiresIn=3600)

    # Upload file to S3 using presigned URL
    files = {'file': open(object_name_to_upload, 'rb')}
    r = requests.post(presigned_url_response['url'],
                      data=presigned_url_response['fields'],
                      files=files)
    logger.warning(
        f"Upload slack file to {presigned_url_response}. Response: {r}")

    location = s3_client.get_bucket_location(
        Bucket=bucket)['LocationConstraint']
    url = "https://s3-%s.amazonaws.com/%s/%s" % (location, bucket, object_key)
    return presigned_url_response, url