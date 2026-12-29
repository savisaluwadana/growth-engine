// One server that is off until you need it, a timer that wakes it, your start link, and storage for daily copies.
// setup.sh fills in the parameters and runs this.

param location string = resourceGroup().location
param vmSize string = 'Standard_B2ms'
param diskGb int = 64
param sshPublicKey string
@description('A last safety net: the server is switched off every day at this time, whatever happens. Sri Lanka time by default.')
param offAt string = '0300'
param timeZone string = 'Sri Lanka Standard Time'

var name = 'growth-engine'
var storageName = 'growth${uniqueString(resourceGroup().id)}'
var api = environment().resourceManager

// ---- Network: nothing on the internet can open a connection to the server. You reach it through Tailscale. ----

resource wall 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${name}-wall'
  location: location
  properties: {
    securityRules: [
      {
        name: 'nothing-from-outside'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Deny'
          protocol: '*'
          sourceAddressPrefix: 'Internet'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '*'
        }
      }
    ]
  }
}

resource network 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${name}-net'
  location: location
  properties: {
    addressSpace: { addressPrefixes: ['10.20.0.0/24'] }
    subnets: [
      {
        name: 'main'
        properties: { addressPrefix: '10.20.0.0/26', networkSecurityGroup: { id: wall.id } }
      }
    ]
  }
}

// Azure only gives a server its own way out to the internet when it has an address.
resource address 'Microsoft.Network/publicIPAddresses@2024-05-01' = {
  name: '${name}-ip'
  location: location
  sku: { name: 'Standard' }
  properties: { publicIPAllocationMethod: 'Static' }
}

resource card 'Microsoft.Network/networkInterfaces@2024-05-01' = {
  name: '${name}-nic'
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'main'
        properties: { subnet: { id: network.properties.subnets[0].id }, publicIPAddress: { id: address.id }, privateIPAllocationMethod: 'Dynamic' }
      }
    ]
  }
}

// ---- The server ----

resource vm 'Microsoft.Compute/virtualMachines@2024-07-01' = {
  name: name
  location: location
  identity: { type: 'SystemAssigned' }
  tags: { wakeAt: 'never', address: '' }
  properties: {
    hardwareProfile: { vmSize: vmSize }
    storageProfile: {
      imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: 'latest' }
      osDisk: { createOption: 'FromImage', diskSizeGB: diskGb, managedDisk: { storageAccountType: 'StandardSSD_LRS' }, deleteOption: 'Delete' }
    }
    osProfile: {
      computerName: name
      #disable-next-line adminusername-should-not-be-literal // there is no password, and nothing outside can connect
      adminUsername: 'growth'
      linuxConfiguration: {
        disablePasswordAuthentication: true
        ssh: { publicKeys: [{ path: '/home/growth/.ssh/authorized_keys', keyData: sshPublicKey }] }
      }
    }
    networkProfile: { networkInterfaces: [{ id: card.id }] }
    diagnosticsProfile: { bootDiagnostics: { enabled: true } }
  }
}

resource net 'Microsoft.DevTestLab/schedules@2018-09-15' = {
  name: 'shutdown-computevm-${name}'
  location: location
  properties: {
    status: 'Enabled'
    taskType: 'ComputeVmShutdownTask'
    dailyRecurrence: { time: offAt }
    timeZoneId: timeZone
    notificationSettings: { status: 'Disabled', timeInMinutes: 30 }
    targetResourceId: vm.id
  }
}

// ---- Daily copies. Private, and deleted after 30 days. ----

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: { allowBlobPublicAccess: false, minimumTlsVersion: 'TLS1_2', supportsHttpsTrafficOnly: true, accessTier: 'Cool' }
}

resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource backups 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'backups'
}

resource code 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'code'
}

resource tidy 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'delete-old-copies'
          type: 'Lifecycle'
          enabled: true
          definition: {
            filters: { blobTypes: ['blockBlob'], prefixMatch: ['backups/'] }
            actions: { baseBlob: { delete: { daysAfterModificationGreaterThan: 30 } } }
          }
        }
      ]
    }
  }
}

// ---- Who may do what ----

// The server: switch itself off, and write on itself when to wake up. It cannot start, resize or make anything.
resource selfRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'growth-engine-self')
  properties: {
    roleName: 'Growth Engine server ${uniqueString(resourceGroup().id)}'
    description: 'Switch itself off and write its own wake up time.'
    type: 'customRole'
    assignableScopes: [resourceGroup().id]
    permissions: [
      {
        actions: [
          'Microsoft.Compute/virtualMachines/read'
          'Microsoft.Compute/virtualMachines/deallocate/action'
          'Microsoft.Resources/tags/read'
          'Microsoft.Resources/tags/write'
        ]
      }
    ]
  }
}

// The timer and your start link: look at the server and start it. Nothing else.
resource wakeRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'growth-engine-wake')
  properties: {
    roleName: 'Growth Engine wake up ${uniqueString(resourceGroup().id)}'
    description: 'Look at the server and start it.'
    type: 'customRole'
    assignableScopes: [resourceGroup().id]
    permissions: [
      {
        actions: [
          'Microsoft.Compute/virtualMachines/read'
          'Microsoft.Compute/virtualMachines/instanceView/read'
          'Microsoft.Compute/virtualMachines/start/action'
        ]
      }
    ]
  }
}

resource selfMay 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vm.id, 'self')
  scope: vm
  properties: { roleDefinitionId: selfRole.id, principalId: vm.identity.principalId, principalType: 'ServicePrincipal' }
}

resource vmMaySave 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, 'vm')
  scope: storage
  properties: {
    // Storage Blob Data Contributor
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')
    principalId: vm.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource timerMay 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vm.id, 'timer')
  scope: vm
  properties: { roleDefinitionId: wakeRole.id, principalId: timer.identity.principalId, principalType: 'ServicePrincipal' }
}

resource buttonMay 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vm.id, 'button')
  scope: vm
  properties: { roleDefinitionId: wakeRole.id, principalId: button.identity.principalId, principalType: 'ServicePrincipal' }
}

// ---- The timer: every 5 minutes it reads the note on the server and starts it when it is time ----

var look = {
  type: 'Http'
  inputs: {
    method: 'GET'
    uri: '${api}${skip(vm.id, 1)}?$expand=instanceView&api-version=2024-07-01'
    authentication: { type: 'ManagedServiceIdentity', audience: api }
  }
  runAfter: {}
}
var start = {
  type: 'Http'
  inputs: {
    method: 'POST'
    uri: '${api}${skip(vm.id, 1)}/start?api-version=2024-07-01'
    authentication: { type: 'ManagedServiceIdentity', audience: api }
  }
  // Answer at once, and do not wait here until the server has started.
  operationOptions: 'DisableAsyncPattern'
}

resource timer 'Microsoft.Logic/workflows@2019-05-01' = {
  name: '${name}-timer'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        every_5_minutes: { type: 'Recurrence', recurrence: { frequency: 'Minute', interval: 5 } }
      }
      actions: {
        look: look
        // A time that has just passed. One that is more than 30 minutes old is ignored, so a broken server is never started again and again.
        when: {
          type: 'Compose'
          inputs: '@if(startsWith(coalesce(body(\'look\')?[\'tags\']?[\'wakeAt\'], \'never\'), \'2\'), body(\'look\')?[\'tags\']?[\'wakeAt\'], \'2000-01-01T00:00:00Z\')'
          runAfter: { look: ['Succeeded'] }
        }
        is_it_time: {
          type: 'If'
          expression: {
            and: [
              { lessOrEquals: ['@ticks(outputs(\'when\'))', '@ticks(utcNow())'] }
              { greater: ['@ticks(outputs(\'when\'))', '@ticks(addMinutes(utcNow(), -30))'] }
              { contains: ['@string(body(\'look\')?[\'properties\']?[\'instanceView\']?[\'statuses\'])', 'PowerState/deallocated'] }
            ]
          }
          actions: { start: start }
          runAfter: { when: ['Succeeded'] }
        }
      }
    }
  }
}

// ---- Your start link. Whoever has it can start the server, but cannot open it. ----

resource button 'Microsoft.Logic/workflows@2019-05-01' = {
  name: '${name}-start'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        open: { type: 'Request', kind: 'Http', inputs: { method: 'GET', schema: {} } }
      }
      actions: {
        look: look
        start: union(start, { runAfter: { look: ['Succeeded'] } })
        answer: {
          type: 'Response'
          kind: 'Http'
          runAfter: { start: ['Succeeded'] }
          inputs: {
            statusCode: 200
            headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' }
            body: '@concat(if(contains(string(body(\'look\')?[\'properties\']?[\'instanceView\']?[\'statuses\']), \'PowerState/running\'), \'Your server is on. Open \', \'Your server is starting. In about 3 minutes, open \'), coalesce(body(\'look\')?[\'tags\']?[\'address\'], \'your screens\'))'
          }
        }
        problem: {
          type: 'Response'
          kind: 'Http'
          runAfter: { start: ['Failed', 'TimedOut', 'Skipped'] }
          inputs: { statusCode: 503, headers: { 'Content-Type': 'text/plain' }, body: 'Azure could not start the server. Wait a minute and open this link again, or look at it in the Azure portal.' }
        }
      }
    }
  }
}

output storage string = storage.name
output startWorkflow string = button.name
