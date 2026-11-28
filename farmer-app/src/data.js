export const demoScans = [
  { id:'s1', crop:'Tomato', disease:'Early Blight', confidence:92, status:'Needs attention', date:'2026-11-26', image:'https://images.unsplash.com/photo-1592921870789-04563d55041c?auto=format&fit=crop&w=600&q=80', severity:'Moderate' },
  { id:'s2', crop:'Wheat', disease:'Healthy', confidence:97, status:'Healthy', date:'2026-11-24', image:'https://images.unsplash.com/photo-1574323347407-f5e1ad6d020b?auto=format&fit=crop&w=600&q=80', severity:'Low' },
  { id:'s3', crop:'Potato', disease:'Late Blight', confidence:88, status:'Needs attention', date:'2026-11-21', image:'https://images.unsplash.com/photo-1518977676601-b53f82aba655?auto=format&fit=crop&w=600&q=80', severity:'High' }
]
export const cropList = ['Tomato','Wheat','Potato','Rice','Cotton','Maize','Apple','Chilli','Other']
export const treatments = {
  'Early Blight': {
    about:'Early blight is a fungal disease that commonly affects tomato and potato plants, often appearing as brown spots with concentric rings on older leaves.',
    symptoms:['Brown circular spots with ring-like patterns','Yellowing around affected areas','Lower leaves may dry and drop'],
    causes:['Warm, humid conditions','Wet foliage for extended periods','Infected plant debris'],
    steps:['Remove and safely dispose of badly affected leaves.','Avoid overhead watering; water near the soil.','Improve spacing and airflow around plants.','Ask a local agricultural expert about suitable fungicide options for your crop and region.'],
    prevention:['Rotate crops where possible','Use healthy planting material','Keep foliage dry and garden tools clean']
  },
  'Late Blight': {
    about:'Late blight is a serious disease of potato and tomato that can spread quickly in cool, wet weather.',
    symptoms:['Water-soaked dark patches','White growth may appear on leaf undersides in humid conditions','Leaves and stems can rapidly collapse'],
    causes:['Cool and wet weather','Infected seed or plant material','Long periods of leaf wetness'],
    steps:['Separate affected plants if possible.','Remove infected plant material safely.','Avoid moving through wet plants.','Seek local agricultural guidance promptly because this disease can spread quickly.'],
    prevention:['Use certified planting material','Monitor during wet weather','Maintain good field sanitation']
  },
  'Healthy': {
    about:'The sample appears healthy in this demonstration. Continue monitoring your crop regularly.',
    symptoms:['No obvious disease symptoms in this demo result'],
    causes:['No disease detected in the sample'],
    steps:['Continue regular crop monitoring.','Maintain balanced irrigation and nutrition.','Take another photo if symptoms develop.'],
    prevention:['Use clean tools','Monitor leaves weekly','Maintain good soil and water management']
  }
}
