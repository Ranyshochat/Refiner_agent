import groovy.json.JsonSlurper
import java.math.BigDecimal


def verify_severity(String image_name, String image_tag, String report_file=null ) {
    // Extract highest severity score of cvss_v3_score from jf build-scan JSON output
    if (!report_file) {
        report_file = "scan_result_*.info.json"
    }
    env.report_file = report_file
    // New JSON structure from jf build-scan --format json: violations[] -> cves[] -> cvss_v3_score: "7.5"
    // Extract the cvss_v3_score numeric value
    highestSeverityValue = sh(script: """cat ${report_file} | \
                        grep -o '\"cvss_v3_score\":[[:space:]]*\"[0-9.]*\"' | \
                        grep -o '[0-9.][0-9.]*' | \
                        sort -rn | head -1""", returnStdout: true).trim()
    if ("${highestSeverityValue}" && "${highestSeverityValue}" != "") {
        log.warn "Highest severity value found for image ${image_name}:${image_tag}: ${highestSeverityValue}"
    } else {
        highestSeverityValue = '0'
        log.debug "No issues found in the scan report for image ${image_name}:${image_tag}"
    }
    return Float.parseFloat(highestSeverityValue)
}

def scan_images(String image_name, String image_tag, String component_name = null) {
    def image_name_sanitized = image_name.replace('/', '_')
    def scan_report_file = "scan_result_${image_name_sanitized}_${image_tag}.info.json"
    def violations_report_file = "violations_${image_name_sanitized}_${image_tag}.json"
    def image_to_scan = "${image_name}:${image_tag}"
    def jfrog_registry = "radcom2.jfrog.io/rci-radcom-ci"
    def jfrog_image_tag = "${jfrog_registry}/${image_name}:${image_tag}"
    def project = "rci"  // JFrog project key
    
    // Construct BUILD_NAME based on whether it's a 3rd party image or not
    def BUILD_NAME
    if (component_name) {
        def component_name_sanitized = component_name.replace('/', '_').replace('-', '_')
        // Check if image_name is different from component_name (indicating 3rd party)
        if (image_name != component_name) {
            // For 3rd party: BUILD_NAME=cijob_${COMPONENT_NAME}_${IMAGE_NAME}
            BUILD_NAME = "cijob_${component_name_sanitized}_${image_name_sanitized}"
            log.info "[scan_image] Building scan name for 3rd party image: ${BUILD_NAME}"
        } else {
            // For regular CI component: BUILD_NAME=cijob_${COMPONENT_NAME}
            BUILD_NAME = "cijob_${component_name_sanitized}"
            log.info "[scan_image] Building scan name for CI component: ${BUILD_NAME}"
        }
    } else {
        // Fallback to old naming convention if component_name not provided
        BUILD_NAME = "ci-job-${image_name_sanitized}"
        log.warn "[scan_image] Using fallback BUILD_NAME (component_name not provided): ${BUILD_NAME}"
    }
    
    def BUILD_NUMBER = "${env.BUILD_NUMBER ?: System.currentTimeMillis()}"
    
    log.info "[scan_image] start scanning image ${image_to_scan} using build-based scanning"

    int exitCode = -1

    try {
        withCredentials([string(credentialsId: 'JFrog_security_tokens', variable: 'TOKEN')]) {

            sh """
                jf c add my-server --url=https://radcom2.jfrog.io --access-token=\$TOKEN --interactive=false --overwrite=true || true
            """
            
            //Tag the image for JFrog Artifactory
            log.info "[scan_image] Tagging image ${image_to_scan} as ${jfrog_image_tag}"
            sh "docker tag ${image_to_scan} ${jfrog_image_tag}"
            
            //Create build
            log.info "[scan_image] Creating build: ${BUILD_NAME} #${BUILD_NUMBER}"
            sh "jf rt bce ${BUILD_NAME} ${BUILD_NUMBER} --project ${project}"
            
            // Push Docker image with build info
            log.info "[scan_image] Pushing image ${jfrog_image_tag} with build metadata"
            def pushExitCode = sh(script: "jf docker push ${jfrog_image_tag} --build-name=${BUILD_NAME} --build-number=${BUILD_NUMBER} --project ${project}", returnStatus: true)
            
            if (pushExitCode != 0) {
                log.warn "[scan_image] Docker push failed (exit code: ${pushExitCode}). Continuing with scan..."
            }
            
            //Publish build info
            log.info "[scan_image] Publishing build info"
            sh "jf rt bp ${BUILD_NAME} ${BUILD_NUMBER} --project ${project}"
            
            
            //Note: jf build-scan waits for indexing and scan completion automatically
            log.info "[scan_image] Scanning build ${BUILD_NAME} #${BUILD_NUMBER} (this will wait for indexing and scan completion)..."
            exitCode = sh(script: "jf build-scan ${BUILD_NAME} ${BUILD_NUMBER} --format json --project ${project} --fail=false > ${scan_report_file}", returnStatus: true)
            
            if (exitCode != 0) {
                log.warn "[scan_image] Build scan returned exit code: ${exitCode}, but report was saved"
            }
            
        }

        if (exitCode != 0) {
            log.warn "$image_to_scan: jf build-scan returned exit code: ${exitCode}"
        }

        log.info "$image_to_scan: Build-based scan completed. JSON report generated."
        
        //archiveArtifacts artifacts: scan_report_file, allowEmptyArchive: false
        archiveArtifacts artifacts: "${scan_report_file}", allowEmptyArchive: false
        log.info "[scan_image] finished scan ${image_to_scan} exitCode=${exitCode}"

        return [exitCode: exitCode, reportFile: scan_report_file]
    }
    catch (Exception e) {
        def errText = "[scan_image] Error scanning image ${image_to_scan} : ${e.getMessage()}"
        log.error errText
        return [exitCode: (exitCode != 0 ? exitCode : -1), reportFile: scan_report_file]
    }
}

def scan_3rdparty_images(images3rdParty, String component_name = null) {
    log.info "3rd party images that will be scanned: ${images3rdParty}"
    log.info "Component name for 3rd party images: ${component_name}"
    def nexusDockerExtRegistry = "nexus3-prod.radcom.co.il:8088"
    def scanResults = []
    
    images3rdParty.each { image ->
        def imageRef = "${image.image}:${image.tag}"
        def image_name_sanitized = (image.image).replace('/', '_')
        def tarFileName = "${image_name_sanitized}_${image.tag}.tar"
        log.info "[docker image] ${imageRef}"
        try {
                withCredentials([[$class: 'UsernamePasswordMultiBinding', credentialsId: 'nexus-admin', usernameVariable: 'NEXUS_USERNAME', passwordVariable: 'NEXUS_PASSWORD']]){
                 sh "crane auth login ${nexusDockerExtRegistry} -u $NEXUS_USERNAME -p $NEXUS_PASSWORD"
                 sh "crane pull ${nexusDockerExtRegistry}/${image.image}:${image.tag} ${tarFileName} --insecure --format=legacy"
                 
                 // Load the tar into Docker so scan_images() can find it
                 log.info "[docker load] Loading ${tarFileName} into Docker"
                 sh "docker load -i ${tarFileName}"
                 
                 // Re-tag the loaded image (which has nexus prefix) to the expected name
                 def loadedImageName = "${nexusDockerExtRegistry}/${image.image}:${image.tag}"
                 log.info "[docker tag] Re-tagging ${loadedImageName} to ${imageRef}"
                 sh "docker tag ${loadedImageName} ${imageRef}"
                 
                 //scan the loaded image - pass component_name to enable proper BUILD_NAME
                 def scanResult = this.scan_images(image.image, image.tag, component_name)
                 def reportFile = scanResult.reportFile
                 def severity = this.verify_severity(image.image, image.tag, reportFile)
                 
                 // Store the scan result
                 scanResults.add([
                     imageName: image.image,
                     imageTag: image.tag,
                     severity: severity,
                     reportFile: reportFile,
                     exitCode: scanResult.exitCode
                 ])
                }
        } catch (Exception e) {
            log.error "Failed to scan 3rd party image ${imageRef}: ${e.getMessage()}"
        } finally {
            log.info "[Cleanup] Removing 3rd party tarball and Docker images for ${imageRef}"
            sh "rm -f ${tarFileName}"
            // Clean up both the nexus-prefixed and re-tagged images
            sh "docker rmi ${nexusDockerExtRegistry}/${image.image}:${image.tag} || true"
            sh "docker rmi ${imageRef} || true"
        }
    }
    
    return scanResults
}

def fullscan_images(String image_name, String image_tag, String component_name = null) {
    def image_name_sanitized = image_name.replace('/', '_')
    def scan_report_file = "fullscan_report_${image_name_sanitized}_${image_tag}.json"
    def image_to_scan = "${image_name}:${image_tag}"
    def jfrog_registry = "radcom2.jfrog.io/rci-radcom-ci"
    def jfrog_image_tag = "${jfrog_registry}/${image_name}:${image_tag}"
    def project = "rci"  // JFrog project key
    
    
    def BUILD_NAME
    if (component_name) {
        def component_name_sanitized = component_name.replace('/', '_').replace('-', '_')
        // Check if image_name is different from component_name (indicating 3rd party)
        if (image_name != component_name) {
            // For 3rd party: BUILD_NAME=fullscan_${COMPONENT_NAME}_${IMAGE_NAME}
            BUILD_NAME = "fullscan_${component_name_sanitized}_${image_name_sanitized}"
            log.info "[fullscan_image] Building scan name for 3rd party image: ${BUILD_NAME}"
        } else {
            // For regular component: BUILD_NAME=fullscan_${COMPONENT_NAME}
            BUILD_NAME = "fullscan_${component_name_sanitized}"
            log.info "[fullscan_image] Building scan name for component: ${BUILD_NAME}"
        }
    } else {
        
        BUILD_NAME = "fullscan-${image_name_sanitized}"
        log.warn "[fullscan_image] Using fallback BUILD_NAME (component_name not provided): ${BUILD_NAME}"
    }
    
    def BUILD_NUMBER = "${env.BUILD_NUMBER ?: System.currentTimeMillis()}"
    
    log.info "[fullscan_image] start full scanning image ${image_to_scan} using build-based scanning"

    int exitCode = -1

    try {
        withCredentials([string(credentialsId: 'JFrog_security_tokens', variable: 'TOKEN')]) {

            sh """
                jf c add my-server --url=https://radcom2.jfrog.io --access-token=\$TOKEN --interactive=false --overwrite=true || true
            """
            
            //Tag the image for JFrog Artifactory
            log.info "[fullscan_image] Tagging image ${image_to_scan} as ${jfrog_image_tag}"
            sh "docker tag ${image_to_scan} ${jfrog_image_tag}"
            
            //Create build
            log.info "[fullscan_image] Creating build: ${BUILD_NAME} #${BUILD_NUMBER}"
            sh "jf rt bce ${BUILD_NAME} ${BUILD_NUMBER} --project ${project}"
            
            // Push Docker image with build info
            log.info "[fullscan_image] Pushing image ${jfrog_image_tag} with build metadata"
            def pushExitCode = sh(script: "jf docker push ${jfrog_image_tag} --build-name=${BUILD_NAME} --build-number=${BUILD_NUMBER} --project ${project}", returnStatus: true)
            
            if (pushExitCode != 0) {
                log.warn "[fullscan_image] Docker push failed (exit code: ${pushExitCode}). Continuing with scan..."
            }
            
            //Publish build info
            log.info "[fullscan_image] Publishing build info"
            sh "jf rt bp ${BUILD_NAME} ${BUILD_NUMBER} --project ${project}"
            
            //Scan the build using build-scan 
            log.info "[fullscan_image] Scanning build ${BUILD_NAME} #${BUILD_NUMBER} "
            def scanExitCode = sh(script: "jf build-scan ${BUILD_NAME} ${BUILD_NUMBER} --format json --project ${project} --fail=false > /dev/null 2>&1", returnStatus: true)
            
            if (scanExitCode != 0) {
                log.warn "[fullscan_image] Build scan returned exit code: ${scanExitCode}"
            }
            
            //Retrieve full Xray report using API with retry logic 
            log.info "[fullscan_image] Retrieving full Xray report (with retry logic)"
            def apiExitCode = -1
            def maxRetries = 3
            def retryCount = 0
            def success = false
            
            while (retryCount < maxRetries && !success) {
                retryCount++
                log.info "[fullscan_image] API call attempt ${retryCount} of ${maxRetries}"
                
                try {
                    timeout(time: 10, unit: 'MINUTES') {
                        apiExitCode = sh(script: """jf xr curl -XGET "/api/v2/summary/build?build_name=${BUILD_NAME}&build_number=${BUILD_NUMBER}&project_key=${project}" --max-time 600 > ${scan_report_file}""", returnStatus: true)
                        
                        if (apiExitCode == 0) {
                            success = true
                            log.info "[fullscan_image] API call succeeded on attempt ${retryCount}"
                        } else {
                            log.warn "[fullscan_image] API call returned exit code: ${apiExitCode} on attempt ${retryCount}"
                        }
                    }
                } catch (Exception e) {
                    log.warn "[fullscan_image] API call timed out on attempt ${retryCount}: ${e.getMessage()}"
                    apiExitCode = 124  
                }
                
                
                if (!success && retryCount < maxRetries) {
                    log.info "[fullscan_image] Waiting 10 seconds before retry..."
                    sleep(10)
                }
            }
            
            if (!success) {
                log.error "[fullscan_image] Failed to retrieve Xray report after ${maxRetries} attempts"
                exitCode = apiExitCode
            } else {
                exitCode = 0
            }
            
        }

        if (exitCode != 0) {
            log.warn "$image_to_scan: Full scan API call returned exit code: ${exitCode}"
        }

        log.info "$image_to_scan: Full scan completed. Full JSON report generated."
        
        
        archiveArtifacts artifacts: "${scan_report_file}", allowEmptyArchive: false
        log.info "[fullscan_image] finished full scan ${image_to_scan} exitCode=${exitCode}"

        return [exitCode: exitCode, reportFile: scan_report_file]
    }
    catch (Exception e) {
        def errText = "[fullscan_image] Error scanning image ${image_to_scan} : ${e.getMessage()}"
        log.error errText
        return [exitCode: (exitCode != 0 ? exitCode : -1), reportFile: scan_report_file]
    }
}

def fullscan_3rdparty_images(images3rdParty, String component_name = null) {
    log.info "3rd party images that will be full scanned: ${images3rdParty}"
    log.info "Component name for 3rd party images: ${component_name}"
    def nexusDockerExtRegistry = "nexus3-prod.radcom.co.il:8088"
    
    images3rdParty.each { image ->
        def imageRef = "${image.image}:${image.tag}"
        def image_name_sanitized = (image.image).replace('/', '_')
        def tarFileName = "${image_name_sanitized}_${image.tag}.tar"
        log.info "[docker image] ${imageRef}"
        try {
                withCredentials([[$class: 'UsernamePasswordMultiBinding', credentialsId: 'nexus-admin', usernameVariable: 'NEXUS_USERNAME', passwordVariable: 'NEXUS_PASSWORD']]){
                 sh "crane auth login ${nexusDockerExtRegistry} -u $NEXUS_USERNAME -p $NEXUS_PASSWORD"
                 sh "crane pull ${nexusDockerExtRegistry}/${image.image}:${image.tag} ${tarFileName} --insecure --format=legacy"
                 
                 
                 log.info "[docker load] Loading ${tarFileName} into Docker"
                 sh "docker load -i ${tarFileName}"
                 
                
                 def loadedImageName = "${nexusDockerExtRegistry}/${image.image}:${image.tag}"
                 log.info "[docker tag] Re-tagging ${loadedImageName} to ${imageRef}"
                 sh "docker tag ${loadedImageName} ${imageRef}"
                 
                 
                 def scanResult = this.fullscan_images(image.image, image.tag, component_name)
                }
        } catch (Exception e) {
            log.error "Failed to full scan 3rd party image ${imageRef}: ${e.getMessage()}"
        } finally {
            log.info "[Cleanup] Removing 3rd party tarball and Docker images for ${imageRef}"
            sh "rm -f ${tarFileName}"
            sh "docker rmi ${nexusDockerExtRegistry}/${image.image}:${image.tag} || true"
            sh "docker rmi ${imageRef} || true"
        }
    }
}
