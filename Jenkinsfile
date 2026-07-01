pipeline {
    agent any

    triggers {
        cron('H/10 * * * *')
    }

    environment {
        // Jenkins credential type: "Secret text", id: gps-api-token
        GPS_API_TOKEN = credentials('gps-api-token')
    }

    stages {
        stage('Setup') {
            steps {
                sh '''
                    if ! python3 -m venv --help > /dev/null 2>&1; then
                        apt-get install -y python3-venv python3-full 2>/dev/null || true
                    fi

                    python3 -m venv venv
                    venv/bin/pip install --upgrade pip --quiet
                    venv/bin/pip install -r requirements.txt --quiet
                '''
            }
        }

        stage('Run GPS Sync') {
            steps {
                sh 'venv/bin/python main.py'
            }
        }
    }

    post {
        success {
            echo '✅ DTC GPS sync completed successfully'
        }
        failure {
            echo '❌ DTC GPS sync failed'
        }
    }
}
