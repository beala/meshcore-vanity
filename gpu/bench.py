"""Public-only Vulkan batch benchmark on an integrated GPU. No device configuration."""
from pathlib import Path
from array import array
from time import perf_counter
import sys, subprocess, hashlib, ctypes, ctypes.util
import vulkan as vk

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'fpga'))
from program import HALF,times
from points import STEP,affine,add,D,P
groups=int(sys.argv[1]) if len(sys.argv)>1 else 16
assert 1<=groups<=256
count=groups*4096
def shader():
    # Alternating 26/25-bit limbs. Odd times odd products have one
    # extra bit of weight. Each convolution column fits 64 bits.
    rows=[]
    for k in range(10):
        for i in range(10):
            j=(k-i)%10
            factor=(19 if i+j>=10 else 1)*(2 if i%2 and j%2 else 1)
            rows.append(f'carry+=uint64_t(a.limb[{i}])*uint64_t(b.limb[{j}]*{factor}u);')
        rows.append(f'result.limb[{k}]=uint(carry)&maskAt({k}); carry>>=widthAt({k});')
    src=(root/'gpu/paired.comp').read_text().replace('// GEN_ROWS','\n'.join(rows))
    path=root/'build/paired.spv'
    subprocess.run(['glslc','-fshader-stage=compute','-o',str(path),'-'],input=src,text=True,check=True)
    return path.read_bytes()

sodium=ctypes.CDLL(ctypes.util.find_library('sodium'))
assert sodium.sodium_init()>=0
seed=bytearray(hashlib.sha512(bytes(32)).digest()[:32])
seed[0]&=248
seed[-1]=(seed[-1]&63)|64
def public(index):
    s=(int.from_bytes(seed,'little')+8*index).to_bytes(32,'little')
    buf=ctypes.create_string_buffer(32)
    assert sodium.crypto_scalarmult_ed25519_base_noclamp(buf,s)==0
    return int.from_bytes(buf.raw,'little')
def put(data,n):
    for i in range(10):
        w=26-i%2
        data.append(n%2**w)
        n>>=w
    assert not n

def inputs():
    data=array('I',[0,0])
    center=add(affine(public(2047)),HALF)
    step=times(4096)
    for _ in range(groups):
        x,y=center
        for v in (x,y,x*y%P): put(data,v)
        center=add(center,step)
    q=HALF
    for _ in range(2048):
        u,v=q
        for value in (u,v,D*u*v%P): put(data,value)
        q=add(q,STEP)
    data[0]=len(data)
    data[1]=len(data)+count*30
    return data

def run():
    code=shader()
    data=inputs()
    size=(data[1]+count)*4
    inst=vk.vkCreateInstance(vk.VkInstanceCreateInfo(),None)
    gpu=next(d for d in vk.vkEnumeratePhysicalDevices(inst)
             if vk.vkGetPhysicalDeviceProperties(d).deviceType==vk.VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU)
    print(vk.vkGetPhysicalDeviceProperties(gpu).deviceName,flush=True)
    family=next(i for i,q in enumerate(vk.vkGetPhysicalDeviceQueueFamilyProperties(gpu))
                if q.queueFlags & vk.VK_QUEUE_COMPUTE_BIT)
    queueinfo=vk.VkDeviceQueueCreateInfo(queueFamilyIndex=family,queueCount=1,pQueuePriorities=[1.0])
    device=vk.vkCreateDevice(gpu,vk.VkDeviceCreateInfo(queueCreateInfoCount=1,pQueueCreateInfos=[queueinfo],
                              pEnabledFeatures=vk.VkPhysicalDeviceFeatures(shaderInt64=True)),None)
    queue=vk.vkGetDeviceQueue(device,family,0)
    buf=vk.vkCreateBuffer(device,vk.VkBufferCreateInfo(size=size,usage=vk.VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                            sharingMode=vk.VK_SHARING_MODE_EXCLUSIVE),None)
    req=vk.vkGetBufferMemoryRequirements(device,buf)
    props=vk.vkGetPhysicalDeviceMemoryProperties(gpu)
    flags=vk.VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|vk.VK_MEMORY_PROPERTY_HOST_COHERENT_BIT
    idx=next(i for i in range(props.memoryTypeCount) if req.memoryTypeBits&(1<<i)
             and props.memoryTypes[i].propertyFlags&flags==flags)
    mem=vk.vkAllocateMemory(device,vk.VkMemoryAllocateInfo(allocationSize=req.size,memoryTypeIndex=idx),None)
    vk.vkBindBufferMemory(device,buf,mem,0)
    mapped=vk.vkMapMemory(device,mem,0,size,0)
    mapped[:len(data)*4]=data.tobytes()
    storage=vk.VK_DESCRIPTOR_TYPE_STORAGE_BUFFER
    stage=vk.VK_SHADER_STAGE_COMPUTE_BIT
    binding=vk.VkDescriptorSetLayoutBinding(binding=0,descriptorType=storage,descriptorCount=1,stageFlags=stage)
    layout=vk.vkCreateDescriptorSetLayout(device,vk.VkDescriptorSetLayoutCreateInfo(bindingCount=1,pBindings=[binding]),None)
    poolsize=vk.VkDescriptorPoolSize(type=storage,descriptorCount=1)
    pool=vk.vkCreateDescriptorPool(device,vk.VkDescriptorPoolCreateInfo(maxSets=1,poolSizeCount=1,pPoolSizes=[poolsize]),None)
    ds=vk.vkAllocateDescriptorSets(device,vk.VkDescriptorSetAllocateInfo(descriptorPool=pool,descriptorSetCount=1,pSetLayouts=[layout]))[0]
    info=vk.VkDescriptorBufferInfo(buffer=buf,offset=0,range=size)
    write=vk.VkWriteDescriptorSet(dstSet=ds,dstBinding=0,descriptorCount=1,descriptorType=storage,pBufferInfo=[info])
    vk.vkUpdateDescriptorSets(device,1,[write],0,None)
    mod=vk.vkCreateShaderModule(device,vk.VkShaderModuleCreateInfo(codeSize=len(code),pCode=code),None)
    pl=vk.vkCreatePipelineLayout(device,vk.VkPipelineLayoutCreateInfo(setLayoutCount=1,pSetLayouts=[layout]),None)
    cs=vk.VkPipelineShaderStageCreateInfo(stage=stage,module=mod,pName='main')
    pipe=vk.vkCreateComputePipelines(device,vk.VK_NULL_HANDLE,1,[vk.VkComputePipelineCreateInfo(stage=cs,layout=pl)],None)[0]
    cp=vk.vkCreateCommandPool(device,vk.VkCommandPoolCreateInfo(queueFamilyIndex=family),None)
    cb=vk.vkAllocateCommandBuffers(device,vk.VkCommandBufferAllocateInfo(commandPool=cp,level=vk.VK_COMMAND_BUFFER_LEVEL_PRIMARY,commandBufferCount=1))[0]
    vk.vkBeginCommandBuffer(cb,vk.VkCommandBufferBeginInfo())
    point=vk.VK_PIPELINE_BIND_POINT_COMPUTE
    vk.vkCmdBindPipeline(cb,point,pipe)
    vk.vkCmdBindDescriptorSets(cb,point,pl,0,1,[ds],0,None)
    vk.vkCmdDispatch(cb,groups,1,1)
    vk.vkEndCommandBuffer(cb)
    submit=vk.VkSubmitInfo(commandBufferCount=1,pCommandBuffers=[cb])
    for _ in range(3):
        start=perf_counter()
        vk.vkQueueSubmit(queue,1,[submit],vk.VK_NULL_HANDLE)
        vk.vkQueueWaitIdle(queue)
        print(f'{count:,} public candidates, {count/(perf_counter()-start):,.0f}/s dispatch only',flush=True)
    result=array('I',mapped[data[1]*4:size])
    vk.vkUnmapMemory(device,mem)
    for fn,v in [(vk.vkDestroyCommandPool,cp),(vk.vkDestroyPipeline,pipe),(vk.vkDestroyPipelineLayout,pl),
                 (vk.vkDestroyShaderModule,mod),(vk.vkDestroyDescriptorPool,pool),(vk.vkDestroyDescriptorSetLayout,layout),
                 (vk.vkDestroyBuffer,buf),(vk.vkFreeMemory,mem)]:
        fn(device,v,None)
    vk.vkDestroyDevice(device,None)
    vk.vkDestroyInstance(inst,None)
    for i,value in enumerate(result):
        assert value==public(i)%2**32,(i,value,public(i)%2**32)
    print('All 32-bit prefixes matched libsodium')
if __name__=='__main__': run()
